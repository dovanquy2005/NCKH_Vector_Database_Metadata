"""Qdrant 1.19.2 / 1.20.2 pure-REST adapter aligned with Spec v1.1 (BanGiao_2026-11-28, D-013).

Key properties:
  - Pure httpx HTTP/REST (no qdrant-client) so every request/response is transparent.
  - Explicit wait=true (QD-1NODE-WAIT) or wait=false (QD-1NODE-NOWAIT).
  - Status mapping (specs/02):
      * completed -> OK
      * acknowledged or wait_timeout WITH operation_id (QD-13) -> ACK
      * 4xx -> FAIL
      * 5xx / timeout without opid / connection error -> INDET
  - Payload indexes created BEFORE data load (QD-11).
  - For ANN runs: indexing_threshold=1 KB and waits for HNSW indexing completion.
  - Uses PUT /points/payload (overwrite_payload, L8) for UPDATE_META.
"""

from __future__ import annotations

import base64
import time
from typing import Any

import httpx
import numpy as np

from vdb_verifier.core.schema import HistoryRecord, OpStatusV11, OpTypeV11


def _arr_to_b64(vec: list[float] | np.ndarray | None) -> str | None:
    """Chuyển danh sách float từ Qdrant JSON sang mảng byte float32 mã hóa base64."""
    if vec is None:
        return None
    arr = np.asarray(vec, dtype=np.float32)
    return base64.b64encode(arr.tobytes()).decode("ascii")


def _filter_ast_to_qdrant_node(flt: dict[str, Any]) -> dict[str, Any]:
    """Đệ quy dịch 1 nút trong cây bộ lọc chuẩn hóa (AST) sang cú pháp must/should/must_not của Qdrant."""
    op = flt.get("op")
    if op == "AND":
        return {"must": [_filter_ast_to_qdrant_node(c) for c in flt.get("args", [])]}
    if op == "OR":
        return {"should": [_filter_ast_to_qdrant_node(c) for c in flt.get("args", [])]}
    if op == "NOT":
        return {"must_not": [_filter_ast_to_qdrant_node(flt["arg"])]}
    field = flt["field"]
    val = flt["value"]
    if op == "EQ":
        return {"key": field, "match": {"value": val}}
    if op == "NE":
        return {"must_not": [{"key": field, "match": {"value": val}}]}
    if op == "IN":
        return {"key": field, "match": {"any": list(val)}}
    rng_map = {"GT": "gt", "GTE": "gte", "LT": "lt", "LTE": "lte"}
    if op in rng_map:
        return {"key": field, "range": {rng_map[op]: val}}
    raise ValueError(f"Unsupported Qdrant filter op: {op!r}")


def filter_ast_to_qdrant(flt: dict[str, Any] | None) -> dict[str, Any] | None:
    """Dịch cây bộ lọc chuẩn hóa sang JSON filter cấp cao nhất của REST API Qdrant."""
    if not flt:
        return None
    node = _filter_ast_to_qdrant_node(flt)
    if any(k in node for k in ("must", "should", "must_not")):
        return node
    return {"must": [node]}


def map_qdrant_write_response(
    http_status: int | None,
    body: dict[str, Any] | None,
    exc: Exception | None = None,
) -> tuple[OpStatusV11, int | None, dict[str, Any] | None]:
    """Ánh xạ phản hồi HTTP của Qdrant thành bộ (status: OK/ACK/FAIL/INDET, WAL opid, error)."""
    if exc is not None or http_status is None:
        return OpStatusV11.INDET, None, {"code": type(exc).__name__ if exc else "NO_RESP", "message": str(exc)}
    if http_status >= 500:
        return OpStatusV11.INDET, None, {"code": f"HTTP_{http_status}", "message": str(body)}
    if 400 <= http_status < 500:
        # Check QD-13 wait_timeout with operation_id if returned in body
        res = (body or {}).get("result") or {}
        opid = res.get("operation_id") if isinstance(res, dict) else None
        if http_status == 408 and opid is not None:
            return OpStatusV11.ACK, int(opid), {"code": "WAIT_TIMEOUT", "message": str(body)}
        return OpStatusV11.FAIL, None, {"code": f"HTTP_{http_status}", "message": str(body)}
    res = (body or {}).get("result") or {}
    opid = res.get("operation_id") if isinstance(res, dict) else None
    st = str(res.get("status", "")).lower() if isinstance(res, dict) else ""
    if st == "completed":
        return OpStatusV11.OK, (int(opid) if opid is not None else None), None
    if st == "acknowledged":
        return OpStatusV11.ACK, (int(opid) if opid is not None else None), None
    return OpStatusV11.INDET, (int(opid) if opid is not None else None), {"code": "UNKNOWN_STATUS", "message": str(body)}


class QdrantRestV11Adapter:
    """Spec v1.1 pure-REST Qdrant adapter."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:56333",
        collection: str = "vdb_items",
        dim: int = 128,
        wait: bool = True,
        contract_id: str | None = None,
        run_id: str = "dev-run",
        config_hash: str = "dev",
        seed: int = 402,
        scenario_id: str = "S11",
        timeout_s: float = 10.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.collection = collection
        self.dim = dim
        self.wait = wait
        self.contract_id = contract_id or ("QD-1NODE-WAIT" if wait else "QD-1NODE-NOWAIT")
        self.run_id = run_id
        self.config_hash = config_hash
        self.seed = seed
        self.scenario_id = scenario_id
        self.timeout_s = timeout_s
        self._client: httpx.Client | None = None

    def connect(self) -> None:
        """Khởi tạo httpx.Client kết nối REST thuần tới Qdrant."""
        self._client = httpx.Client(base_url=self.base_url, timeout=self.timeout_s)

    def close(self) -> None:
        """Đóng phiên HTTP client tới Qdrant."""
        if self._client is not None:
            self._client.close()
            self._client = None

    def reset_collection(
        self,
        with_hnsw: bool = True,
        hnsw_config: dict[str, Any] | None = None,
    ) -> None:
        """Xóa và tạo mới collection đơn nút (shard=1, replica=1) kèm tạo sẵn 6 payload index trước khi nạp dữ liệu."""
        assert self._client is not None
        self._client.delete(f"/collections/{self.collection}")
        opt_cfg = {"indexing_threshold": 1 if with_hnsw else 100000}
        payload: dict[str, Any] = {
            "vectors": {"size": self.dim, "distance": "Cosine"},
            "shard_number": 1,
            "replication_factor": 1,
            "optimizers_config": opt_cfg,
        }
        if hnsw_config is not None:
            payload["hnsw_config"] = hnsw_config
        r = self._client.put(f"/collections/{self.collection}", json=payload)
        r.raise_for_status()
        # QD-11: tạo đủ 6 payload index TRƯỚC khi nạp vector
        for field, schema in (
            ("category", "keyword"),
            ("brand", "keyword"),
            ("price", "integer"),
            ("is_active", "bool"),
            ("batch_id", "integer"),
            ("m_wid", "integer"),
        ):
            ir = self._client.put(
                f"/collections/{self.collection}/index?wait=true",
                json={"field_name": field, "field_schema": schema},
            )
            ir.raise_for_status()

    def wait_for_hnsw_ready(self, min_indexed: int, timeout_s: float = 30.0) -> dict[str, Any]:
        """Chờ Qdrant đánh xong chỉ mục HNSW (status=='green' và số vector đã index >= min_indexed) trước khi chạy ANN."""
        assert self._client is not None
        deadline = time.monotonic() + timeout_s
        last: dict[str, Any] = {}
        while time.monotonic() < deadline:
            r = self._client.get(f"/collections/{self.collection}")
            r.raise_for_status()
            last = r.json().get("result", {})
            if last.get("status") == "green" and int(last.get("indexed_vectors_count") or 0) >= min_indexed:
                return last
            time.sleep(0.1)
        return last

    def drop_collection(self) -> None:
        """Xóa collection khỏi Qdrant sau khi kết thúc lượt chạy để không sót rác."""
        if self._client is not None:
            self._client.delete(f"/collections/{self.collection}")

    def execute_write(
        self,
        op_id: int,
        client_id: int,
        op_type: OpTypeV11,
        key: int,
        wid: int,
        vec: np.ndarray | None = None,
        meta: dict[str, Any] | None = None,
        gid: int | None = None,
        wait_override: bool | None = None,
    ) -> HistoryRecord:
        """Thực thi 1 lệnh ghi Qdrant (UPSERT/UPDATE_VEC/UPDATE_META/DELETE) với cờ wait=true/false và lưu WAL opid."""
        assert self._client is not None
        wait_flag = self.wait if wait_override is None else wait_override
        w_str = "true" if wait_flag else "false"
        inv_ns = time.monotonic_ns()
        http_status: int | None = None
        body: dict[str, Any] | None = None
        exc: Exception | None = None

        try:
            if op_type == OpTypeV11.UPSERT:
                assert vec is not None and meta is not None
                resp = self._client.put(
                    f"/collections/{self.collection}/points?wait={w_str}",
                    json={"points": [{"id": key, "vector": vec.tolist(), "payload": meta}]},
                )
            elif op_type == OpTypeV11.UPDATE_VEC:
                assert vec is not None
                resp = self._client.put(
                    f"/collections/{self.collection}/points/vectors?wait={w_str}",
                    json={"points": [{"id": key, "vector": vec.tolist()}]},
                )
            elif op_type == OpTypeV11.UPDATE_META:
                assert meta is not None
                # L8: overwrite_payload via PUT
                resp = self._client.put(
                    f"/collections/{self.collection}/points/payload?wait={w_str}",
                    json={"payload": meta, "points": [key]},
                )
            elif op_type == OpTypeV11.DELETE:
                resp = self._client.post(
                    f"/collections/{self.collection}/points/delete?wait={w_str}",
                    json={"points": [key]},
                )
            else:
                raise ValueError(f"Unsupported Qdrant write op (C1 forbids INSERT): {op_type}")
            http_status = resp.status_code
            body = resp.json() if resp.content else {}
        except Exception as e:
            exc = e

        resp_ns = time.monotonic_ns()
        status, opid, err = map_qdrant_write_response(http_status, body, exc)
        return HistoryRecord(
            run_id=self.run_id,
            config_hash=self.config_hash,
            seed=self.seed,
            scenario_id=self.scenario_id,
            contract_id=self.contract_id,
            op_id=op_id,
            client_id=client_id,
            session_id=f"qd:{self.base_url}",
            type=op_type,
            key=key,
            wid=wid,
            gid=gid,
            inv_ns=inv_ns,
            resp_ns=resp_ns,
            status=status,
            error=err,
            opid=opid,
            collection=self.collection,
            shard=0,
            inputs={"meta": meta, "wait": wait_flag} if meta is not None else {"wait": wait_flag},
        )

    def execute_get(self, op_id: int, client_id: int, key: int) -> HistoryRecord:
        """Thực thi lệnh đọc điểm retrieve (POST /points) kèm vector và payload, trả về HistoryRecord."""
        assert self._client is not None
        inv_ns = time.monotonic_ns()
        status = OpStatusV11.OK
        err: dict[str, Any] | None = None
        output: dict[str, Any] = {"found": False, "vec_b64": None, "payload": None}
        try:
            resp = self._client.post(
                f"/collections/{self.collection}/points",
                json={"ids": [key], "with_payload": True, "with_vector": True},
            )
            if resp.status_code >= 500:
                status = OpStatusV11.INDET
                err = {"code": f"HTTP_{resp.status_code}", "message": resp.text}
            elif resp.status_code >= 400:
                status = OpStatusV11.FAIL
                err = {"code": f"HTTP_{resp.status_code}", "message": resp.text}
            else:
                pts = resp.json().get("result", [])
                if pts:
                    pt = pts[0]
                    output = {
                        "found": True,
                        "vec_b64": _arr_to_b64(pt.get("vector")),
                        "payload": pt.get("payload"),
                    }
        except Exception as exc:
            status = OpStatusV11.INDET
            err = {"code": type(exc).__name__, "message": str(exc)}
        resp_ns = time.monotonic_ns()
        return HistoryRecord(
            run_id=self.run_id,
            config_hash=self.config_hash,
            seed=self.seed,
            scenario_id=self.scenario_id,
            contract_id=self.contract_id,
            op_id=op_id,
            client_id=client_id,
            session_id=f"qd:{self.base_url}",
            type=OpTypeV11.GET,
            key=key,
            inv_ns=inv_ns,
            resp_ns=resp_ns,
            status=status,
            error=err,
            collection=self.collection,
            shard=0,
            outputs=output,
        )

    def execute_search(
        self,
        op_id: int,
        client_id: int,
        query_vec: np.ndarray,
        query_seq: int,
        k: int = 10,
        mode: str = "exact",
        flt: dict[str, Any] | None = None,
        raw_qdrant_filter: dict[str, Any] | None = None,
        hnsw_ef: int | None = None,
    ) -> HistoryRecord:
        """Thực thi lệnh SEARCH (POST /points/query) ở chế độ exact hoặc ann, quy đổi similarity -> distance = 1 - score."""
        assert self._client is not None
        params: dict[str, Any] = {"exact": (mode == "exact")}
        if mode == "ann" and hnsw_ef is not None:
            params["hnsw_ef"] = int(hnsw_ef)
        req_body: dict[str, Any] = {
            "query": query_vec.tolist(),
            "limit": k,
            "with_payload": True,
            "with_vector": True,
            "params": params,
        }
        q_flt = raw_qdrant_filter if raw_qdrant_filter is not None else filter_ast_to_qdrant(flt)
        if q_flt is not None:
            req_body["filter"] = q_flt

        inv_ns = time.monotonic_ns()
        status = OpStatusV11.OK
        err: dict[str, Any] | None = None
        results: list[dict[str, Any]] = []
        try:
            resp = self._client.post(f"/collections/{self.collection}/points/query", json=req_body)
            if resp.status_code >= 500:
                status = OpStatusV11.INDET
                err = {"code": f"HTTP_{resp.status_code}", "message": resp.text}
            elif resp.status_code >= 400:
                status = OpStatusV11.FAIL
                err = {"code": f"HTTP_{resp.status_code}", "message": resp.text}
            else:
                pts = resp.json().get("result", {}).get("points", [])
                for pt in pts:
                    # specs/07 §3: Qdrant Cosine score is similarity -> distance = 1 - score
                    sim = float(pt["score"])
                    results.append(
                        {
                            "id": int(pt["id"]),
                            "score": 1.0 - sim,
                            "raw_similarity": sim,
                            "vec_b64": _arr_to_b64(pt.get("vector")),
                            "payload": pt.get("payload"),
                        }
                    )
        except Exception as exc:
            status = OpStatusV11.INDET
            err = {"code": type(exc).__name__, "message": str(exc)}
        resp_ns = time.monotonic_ns()
        return HistoryRecord(
            run_id=self.run_id,
            config_hash=self.config_hash,
            seed=self.seed,
            scenario_id=self.scenario_id,
            contract_id=self.contract_id,
            op_id=op_id,
            client_id=client_id,
            session_id=f"qd:{self.base_url}",
            type=OpTypeV11.SEARCH,
            inv_ns=inv_ns,
            resp_ns=resp_ns,
            status=status,
            error=err,
            collection=self.collection,
            shard=0,
            inputs={
                "query_seq": query_seq,
                "filter": flt,
                "k": k,
                "mode": mode,
                "hnsw_ef": hnsw_ef,
            },
            outputs=results,
        )
