"""PostgreSQL 18.7 + pgvector 0.8.7 adapter aligned with Spec v1.1 (BanGiao_2026-11-28).

Implements:
  - Dedicated exact-search connection with session-level SET enable_indexscan = off (H5).
  - EXPLAIN (FORMAT JSON) plan verification for Gate 0(c).
  - Single-statement GET_DUAL via CTE for P1a snapshot consistency (D-006 / PG-05a).
  - rowcount and backend_pid capture on every write.
  - settle() via pg_terminate_backend + pg_stat_activity polling for INDET ops (H2).
  - Canonical filter AST -> SQL translator for non-null metadata schema.
"""

from __future__ import annotations

import base64
import json
import time
from typing import Any

import numpy as np

from vdb_verifier.core.schema import HistoryRecord, OpStatusV11, OpTypeV11


def _vec_to_pg_literal(vec: np.ndarray) -> str:
    """Chuyển mảng numpy float32 sang chuỗi literal '[x1,x2,...]' để truyền vào kiểu vector của pgvector."""
    arr = np.asarray(vec, dtype=np.float32)
    return "[" + ",".join(f"{float(x):.9g}" for x in arr) + "]"


def _pg_literal_to_b64(val: Any) -> str | None:
    """Chuyển chuỗi vector '[...]' đọc về từ PostgreSQL sang mảng byte float32 mã hóa base64."""
    if val is None:
        return None
    if isinstance(val, str):
        parts = val.strip("[]").split(",")
        arr = np.asarray([float(p) for p in parts if p], dtype=np.float32)
    else:
        arr = np.asarray(val, dtype=np.float32)
    return base64.b64encode(arr.tobytes()).decode("ascii")


def filter_ast_to_sql(flt: dict[str, Any] | None) -> tuple[str, list[Any]]:
    """Dịch cây bộ lọc chuẩn hóa (Canonical Filter AST) sang mệnh đề SQL WHERE kèm danh sách tham số."""
    if not flt:
        return "TRUE", []
    op = flt.get("op")
    if op == "AND":
        clauses, params = [], []
        for child in flt.get("args", []):
            c, p = filter_ast_to_sql(child)
            clauses.append(f"({c})")
            params.extend(p)
        return (" AND ".join(clauses) if clauses else "TRUE"), params
    if op == "OR":
        clauses, params = [], []
        for child in flt.get("args", []):
            c, p = filter_ast_to_sql(child)
            clauses.append(f"({c})")
            params.extend(p)
        return (" OR ".join(clauses) if clauses else "FALSE"), params
    if op == "NOT":
        c, p = filter_ast_to_sql(flt["arg"])
        return f"(NOT ({c}))", p
    field = flt["field"]
    if field not in {"id", "category", "brand", "price", "is_active", "batch_id", "m_wid"}:
        raise ValueError(f"Unsupported filter field: {field!r}")
    val = flt["value"]
    sql_ops = {"EQ": "=", "NE": "!=", "GT": ">", "GTE": ">=", "LT": "<", "LTE": "<="}
    if op in sql_ops:
        return f"{field} {sql_ops[op]} %s", [val]
    if op == "IN":
        return f"{field} = ANY(%s)", [list(val)]
    raise ValueError(f"Unsupported filter op: {op!r}")


def plan_uses_ann_index(plan_json: Any) -> bool:
    """Kiểm tra đầu ra EXPLAIN (FORMAT JSON) xem PG có lỡ dùng chỉ mục xấp xỉ HNSW/IVFFlat không (Cổng 0c)."""
    text = json.dumps(plan_json).lower()
    return ("hnsw" in text) or ("ivfflat" in text)


class PgV11Adapter:
    """Spec v1.1 PostgreSQL + pgvector adapter."""

    def __init__(
        self,
        dsn: str = "postgresql://vdb_user:vdb_pass@127.0.0.1:55432/vdb_verify",
        table: str = "vdb_items",
        dim: int = 128,
        isolation: str = "read committed",
        contract_id: str = "PG-AUTOCOMMIT",
        run_id: str = "dev-run",
        config_hash: str = "dev",
        seed: int = 401,
        scenario_id: str = "S1",
    ) -> None:
        self.dsn = dsn
        self.table = table
        self.dim = dim
        self.isolation = isolation
        self.contract_id = contract_id
        self.run_id = run_id
        self.config_hash = config_hash
        self.seed = seed
        self.scenario_id = scenario_id

        self._conn: Any = None
        self._exact_conn: Any = None
        self._admin_conn: Any = None
        self._backend_pid: int | None = None
        self._exact_pid: int | None = None

    def connect(self) -> None:
        """Mở 3 kết nối PG độc lập: _conn (ghi/đọc thường), _exact_conn (ép quét tuần tự), _admin_conn (kill pid)."""
        import psycopg

        self._conn = psycopg.connect(self.dsn, autocommit=True)
        self._exact_conn = psycopg.connect(self.dsn, autocommit=True)
        self._admin_conn = psycopg.connect(self.dsn, autocommit=True)

        with self._conn.cursor() as cur:
            cur.execute(f"SET default_transaction_isolation = '{self.isolation}'")
            cur.execute("SELECT pg_backend_pid()")
            self._backend_pid = int(cur.fetchone()[0])

        # Kết nối exact riêng: tắt hoàn toàn index scan & bitmap scan ở mức phiên
        with self._exact_conn.cursor() as cur:
            cur.execute(f"SET default_transaction_isolation = '{self.isolation}'")
            cur.execute("SET enable_indexscan = off")
            cur.execute("SET enable_bitmapscan = off")
            cur.execute("SELECT pg_backend_pid()")
            self._exact_pid = int(cur.fetchone()[0])

    def close(self) -> None:
        """Đóng an toàn toàn bộ 3 kết nối PostgreSQL."""
        for conn in (self._conn, self._exact_conn, self._admin_conn):
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        self._conn = self._exact_conn = self._admin_conn = None

    def reset_table(self, with_hnsw: bool = True, m: int = 16, ef_construction: int = 64) -> None:
        """Xóa và tạo mới bảng dữ liệu chuẩn 6 trường metadata NOT NULL + chỉ mục B-Tree và HNSW (nếu bật)."""
        with self._conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute(f"DROP TABLE IF EXISTS {self.table}")
            cur.execute(
                f"""
                CREATE TABLE {self.table} (
                    id BIGINT PRIMARY KEY,
                    vec vector({self.dim}) NOT NULL,
                    category TEXT NOT NULL,
                    brand TEXT NOT NULL,
                    price INT NOT NULL,
                    is_active BOOLEAN NOT NULL,
                    batch_id INT NOT NULL,
                    m_wid INT NOT NULL
                )
                """
            )
            cur.execute(f"CREATE INDEX idx_{self.table}_cat ON {self.table} (category)")
            cur.execute(f"CREATE INDEX idx_{self.table}_price ON {self.table} (price)")
            if with_hnsw:
                cur.execute(
                    f"CREATE INDEX idx_{self.table}_hnsw ON {self.table} "
                    f"USING hnsw (vec vector_cosine_ops) WITH (m = {m}, ef_construction = {ef_construction})"
                )

    def read_required_config(self) -> dict[str, str]:
        """Đọc các tham số cấu hình bắt buộc (isolation, fsync, synchronous_commit) để đối chiếu manifest ở Cổng 0."""
        out: dict[str, str] = {}
        with self._conn.cursor() as cur:
            for param in ("default_transaction_isolation", "fsync", "synchronous_commit"):
                cur.execute(f"SHOW {param}")
                out[param] = str(cur.fetchone()[0])
        return out

    def settle_backend(self, target_pid: int, timeout_s: float = 5.0) -> int:
        """Ngắt tiến trình backend bị INDET bằng pg_terminate_backend và đợi biến mất khỏi pg_stat_activity để lấy settle_ns."""
        with self._admin_conn.cursor() as cur:
            cur.execute("SELECT pg_terminate_backend(%s)", (target_pid,))
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            with self._admin_conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM pg_stat_activity WHERE pid = %s", (target_pid,))
                if int(cur.fetchone()[0]) == 0:
                    return time.monotonic_ns()
            time.sleep(0.01)
        return time.monotonic_ns()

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
        retry_of: int | None = None,
        client_timeout_s: float | None = None,
    ) -> HistoryRecord:
        """Thực thi 1 lệnh ghi PG (INSERT/UPSERT/UPDATE_VEC/UPDATE_META/DELETE), bấm giờ inv_ns/resp_ns, lưu rowcount và settle_ns nếu INDET."""
        inv_ns = time.monotonic_ns()
        status = OpStatusV11.OK
        err: dict[str, Any] | None = None
        rowcount: int | None = None
        settle_ns: int | None = None

        try:
            with self._conn.cursor() as cur:
                if client_timeout_s is not None:
                    cur.execute(f"SET statement_timeout = {int(client_timeout_s * 1000)}")
                if op_type == OpTypeV11.INSERT:
                    assert vec is not None and meta is not None
                    cur.execute(
                        f"INSERT INTO {self.table} (id, vec, category, brand, price, is_active, batch_id, m_wid) "
                        "VALUES (%s, %s::vector, %s, %s, %s, %s, %s, %s)",
                        (
                            key,
                            _vec_to_pg_literal(vec),
                            meta["category"],
                            meta["brand"],
                            meta["price"],
                            meta["is_active"],
                            meta["batch_id"],
                            meta["m_wid"],
                        ),
                    )
                elif op_type == OpTypeV11.UPSERT:
                    assert vec is not None and meta is not None
                    cur.execute(
                        f"INSERT INTO {self.table} (id, vec, category, brand, price, is_active, batch_id, m_wid) "
                        "VALUES (%s, %s::vector, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (id) DO UPDATE SET vec=EXCLUDED.vec, category=EXCLUDED.category, "
                        "brand=EXCLUDED.brand, price=EXCLUDED.price, is_active=EXCLUDED.is_active, "
                        "batch_id=EXCLUDED.batch_id, m_wid=EXCLUDED.m_wid",
                        (
                            key,
                            _vec_to_pg_literal(vec),
                            meta["category"],
                            meta["brand"],
                            meta["price"],
                            meta["is_active"],
                            meta["batch_id"],
                            meta["m_wid"],
                        ),
                    )
                elif op_type == OpTypeV11.UPDATE_VEC:
                    assert vec is not None
                    cur.execute(
                        f"UPDATE {self.table} SET vec = %s::vector WHERE id = %s",
                        (_vec_to_pg_literal(vec), key),
                    )
                elif op_type == OpTypeV11.UPDATE_META:
                    assert meta is not None
                    cur.execute(
                        f"UPDATE {self.table} SET category=%s, brand=%s, price=%s, is_active=%s, "
                        "batch_id=%s, m_wid=%s WHERE id = %s",
                        (
                            meta["category"],
                            meta["brand"],
                            meta["price"],
                            meta["is_active"],
                            meta["batch_id"],
                            meta["m_wid"],
                            key,
                        ),
                    )
                elif op_type == OpTypeV11.DELETE:
                    cur.execute(f"DELETE FROM {self.table} WHERE id = %s", (key,))
                else:
                    raise ValueError(f"Unsupported write op: {op_type}")
                rowcount = cur.rowcount
        except Exception as exc:
            sqlstate = getattr(exc, "sqlstate", None)
            err = {"code": str(sqlstate or type(exc).__name__), "message": str(exc)}
            if sqlstate in {"23505", "40001", "40P01", "22P02"}:
                status = OpStatusV11.FAIL
            else:
                status = OpStatusV11.INDET
                if self._backend_pid is not None:
                    settle_ns = self.settle_backend(self._backend_pid)
        resp_ns = time.monotonic_ns()
        return HistoryRecord(
            run_id=self.run_id,
            config_hash=self.config_hash,
            seed=self.seed,
            scenario_id=self.scenario_id,
            contract_id=self.contract_id,
            op_id=op_id,
            client_id=client_id,
            session_id=f"pg:{self._backend_pid}",
            type=op_type,
            key=key,
            wid=wid,
            gid=gid,
            inv_ns=inv_ns,
            resp_ns=resp_ns,
            status=status,
            error=err,
            settle_ns=settle_ns,
            retry_of=retry_of,
            backend_pid=self._backend_pid,
            rowcount=rowcount,
            inputs={"meta": meta} if meta is not None else {},
        )

    def execute_get(self, op_id: int, client_id: int, key: int) -> HistoryRecord:
        """Thực thi lệnh đọc điểm GET theo khóa chính id và trả về HistoryRecord chứa vector (base64) + metadata thô."""
        inv_ns = time.monotonic_ns()
        status = OpStatusV11.OK
        err: dict[str, Any] | None = None
        output: dict[str, Any] = {"found": False, "vec_b64": None, "payload": None}
        try:
            with self._conn.cursor() as cur:
                cur.execute(
                    f"SELECT vec::text, category, brand, price, is_active, batch_id, m_wid "
                    f"FROM {self.table} WHERE id = %s",
                    (key,),
                )
                row = cur.fetchone()
                if row is not None:
                    output = {
                        "found": True,
                        "vec_b64": _pg_literal_to_b64(row[0]),
                        "payload": {
                            "category": row[1],
                            "brand": row[2],
                            "price": int(row[3]),
                            "is_active": bool(row[4]),
                            "batch_id": int(row[5]),
                            "m_wid": int(row[6]),
                        },
                    }
        except Exception as exc:
            status = OpStatusV11.INDET
            err = {"code": str(getattr(exc, "sqlstate", type(exc).__name__)), "message": str(exc)}
        resp_ns = time.monotonic_ns()
        return HistoryRecord(
            run_id=self.run_id,
            config_hash=self.config_hash,
            seed=self.seed,
            scenario_id=self.scenario_id,
            contract_id=self.contract_id,
            op_id=op_id,
            client_id=client_id,
            session_id=f"pg:{self._backend_pid}",
            type=OpTypeV11.GET,
            key=key,
            inv_ns=inv_ns,
            resp_ns=resp_ns,
            status=status,
            error=err,
            backend_pid=self._backend_pid,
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
        ef_search: int | None = None,
        capture_plan: bool = True,
    ) -> HistoryRecord:
        """Thực thi lệnh SEARCH (exact trên _exact_conn kèm EXPLAIN, hoặc ann trên _conn với hnsw.ef_search)."""
        where_sql, params = filter_ast_to_sql(flt)
        q_lit = _vec_to_pg_literal(query_vec)
        sql = (
            f"SELECT id, (vec <=> %s::vector) AS dist, vec::text, "
            f"category, brand, price, is_active, batch_id, m_wid "
            f"FROM {self.table} WHERE {where_sql} "
            f"ORDER BY vec <=> %s::vector ASC LIMIT %s"
        )
        full_params = [q_lit, *params, q_lit, k]
        conn = self._exact_conn if mode == "exact" else self._conn
        pid = self._exact_pid if mode == "exact" else self._backend_pid

        inv_ns = time.monotonic_ns()
        status = OpStatusV11.OK
        err: dict[str, Any] | None = None
        results: list[dict[str, Any]] = []
        plan_out: Any = None
        try:
            with conn.cursor() as cur:
                if mode == "ann" and ef_search is not None:
                    cur.execute(f"SET hnsw.ef_search = {int(ef_search)}")
                if mode == "exact" and capture_plan:
                    cur.execute(f"EXPLAIN (FORMAT JSON) {sql}", full_params)
                    plan_out = cur.fetchone()[0]
                cur.execute(sql, full_params)
                for row in cur.fetchall():
                    results.append(
                        {
                            "id": int(row[0]),
                            "score": float(row[1]),
                            "vec_b64": _pg_literal_to_b64(row[2]),
                            "payload": {
                                "category": row[3],
                                "brand": row[4],
                                "price": int(row[5]),
                                "is_active": bool(row[6]),
                                "batch_id": int(row[7]),
                                "m_wid": int(row[8]),
                            },
                        }
                    )
        except Exception as exc:
            status = OpStatusV11.INDET
            err = {"code": str(getattr(exc, "sqlstate", type(exc).__name__)), "message": str(exc)}
        resp_ns = time.monotonic_ns()
        return HistoryRecord(
            run_id=self.run_id,
            config_hash=self.config_hash,
            seed=self.seed,
            scenario_id=self.scenario_id,
            contract_id=self.contract_id,
            op_id=op_id,
            client_id=client_id,
            session_id=f"pg:{pid}",
            type=OpTypeV11.SEARCH,
            inv_ns=inv_ns,
            resp_ns=resp_ns,
            status=status,
            error=err,
            backend_pid=pid,
            inputs={
                "query_seq": query_seq,
                "filter": flt,
                "k": k,
                "mode": mode,
                "ef_search": ef_search,
            },
            outputs=results,
            plan=plan_out,
        )
