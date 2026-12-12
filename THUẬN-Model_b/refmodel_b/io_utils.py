"""Định nghĩa kiểu dữ liệu, đọc bundle đầu vào và ghi kết quả Model B."""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# Trạng thái khóa: None là vắng mặt (⊥); (vid, mid) là phiên bản vector và metadata.
State = Optional[tuple[int, int]]

WRITE_TYPES: frozenset[str] = frozenset(
    {"UPSERT", "INSERT", "UPDATE_VECTOR", "UPDATE_META", "DELETE"}
)
READ_GET_TYPES: frozenset[str] = frozenset({"GET"})
READ_SEARCH_TYPES: frozenset[str] = frozenset({"SEARCH", "SEARCH_ID", "GET_DUAL"})


@dataclass(frozen=True)
class Contract:
    """Chế độ nhất quán và ngưỡng sai số của hệ được kiểm tra."""
    contract_id: str
    semantics: str  # "sync_linearizable" | "async_ordered"
    tau: float = 2e-4
    tau_score: float = 1e-4

    @property
    def is_pg(self) -> bool:
        return self.contract_id.upper().startswith("PG")


@dataclass(frozen=True)
class Op:
    """Một thao tác. inv_ns là lúc gọi, resp_ns là lúc nhận phản hồi."""
    op_id: int
    client_id: int
    op_type: str
    key: Optional[int]
    wid: Optional[int]
    gid: Optional[int]
    inv_ns: int
    resp_ns: int
    status: str  # "OK" | "ACK" | "FAIL" | "INDET"
    opid: Optional[int] = None
    shard: Optional[int] = None
    settle_ns: Optional[int] = None
    retry_of: Optional[int] = None
    rowcount: Optional[int] = None
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: Any = None


@dataclass
class Bundle:
    """Hợp đồng, vector, metadata, vector truy vấn và lịch sử thao tác."""
    contract: Contract
    dim: int
    vectors: dict[int, list[float]]
    meta: dict[int, dict[str, Any]]
    queries: dict[int, list[float]]
    ops: list[Op]


def sort_states(states: set[State]) -> list[Optional[list[int]]]:
    """Xuất null trước, rồi sắp tăng dần theo cặp phiên bản (vid, mid)."""
    result: list[Optional[list[int]]] = []
    if None in states:
        result.append(None)
    present = sorted(s for s in states if s is not None)
    for vid, mid in present:
        result.append([vid, mid])
    return result


def _int_key_map(raw: dict[str, Any] | None) -> dict[int, Any]:
    """Đổi khóa chuỗi trong JSON thành ID số nguyên."""
    if not raw:
        return {}
    return {int(k): v for k, v in raw.items()}


def load_bundle(bundle_dir: Path) -> Bundle:
    """Đọc contract.json, values.json và từng dòng của history.jsonl."""
    contract_path = bundle_dir / "contract.json"
    values_path = bundle_dir / "values.json"
    history_path = bundle_dir / "history.jsonl"

    with contract_path.open("r", encoding="utf-8") as f:
        c_raw = json.load(f)
    contract = Contract(
        contract_id=str(c_raw["contract_id"]),
        semantics=str(c_raw["semantics"]),
        tau=float(c_raw.get("tau", 2e-4)),
        tau_score=float(c_raw.get("tau_score", 1e-4)),
    )

    with values_path.open("r", encoding="utf-8") as f:
        v_raw = json.load(f)
    dim = int(v_raw["dim"])
    vectors = {
        int(k): [float(x) for x in vec]
        for k, vec in (v_raw.get("vectors") or {}).items()
    }
    meta = _int_key_map(v_raw.get("meta"))
    queries = {
        int(k): [float(x) for x in vec]
        for k, vec in (v_raw.get("queries") or {}).items()
    }

    ops: list[Op] = []
    with history_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            ops.append(
                Op(
                    op_id=int(r["op_id"]),
                    client_id=int(r.get("client_id", 0)),
                    op_type=str(r["type"]),
                    key=int(r["key"]) if r.get("key") is not None else None,
                    wid=int(r["wid"]) if r.get("wid") is not None else None,
                    gid=int(r["gid"]) if r.get("gid") is not None else None,
                    inv_ns=int(r["inv_ns"]),
                    resp_ns=int(r["resp_ns"]),
                    status=str(r["status"]),
                    opid=int(r["opid"]) if r.get("opid") is not None else None,
                    shard=int(r["shard"]) if r.get("shard") is not None else None,
                    settle_ns=(
                        int(r["settle_ns"])
                        if r.get("settle_ns") is not None
                        else None
                    ),
                    retry_of=(
                        int(r["retry_of"])
                        if r.get("retry_of") is not None
                        else None
                    ),
                    rowcount=(
                        int(r["rowcount"])
                        if r.get("rowcount") is not None
                        else None
                    ),
                    inputs=r.get("inputs") or {},
                    outputs=r.get("outputs"),
                )
            )

    return Bundle(
        contract=contract,
        dim=dim,
        vectors=vectors,
        meta=meta,
        queries=queries,
        ops=ops,
    )


def write_output(path: Path, records: Iterable[dict[str, Any]]) -> None:
    """Ghi một dòng JSON cho mỗi kết quả đánh giá."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
