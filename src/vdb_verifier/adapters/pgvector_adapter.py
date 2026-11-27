"""PostgreSQL 18 + pgvector 0.8.6 Adapter with Grey-Box Telemetry.

Aligned with Table 8a (PG-01..PG-06), Table 11, Table 12, and Appendix B.1.
"""

from __future__ import annotations

from contextlib import suppress
from typing import Any

from vdb_verifier.adapters.base import AdapterResult, VectorDBAdapter
from vdb_verifier.core.models import (
    AbstractRecord,
    MetadataRecord,
    ObservationCapabilities,
    OperationStatus,
    SearchProfile,
    SUTType,
)
from vdb_verifier.filters.ast import FilterExpr
from vdb_verifier.filters.translators import to_postgres_sql


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{float(x):.8g}" for x in vec) + "]"


def _parse_vec(raw: Any) -> list[float]:
    if isinstance(raw, list):
        return [float(x) for x in raw]
    if isinstance(raw, str):
        stripped = raw.strip().lstrip("[").rstrip("]")
        return [float(x) for x in stripped.split(",")] if stripped else []
    return [float(x) for x in raw]


class PgVectorAdapter(VectorDBAdapter):
    """Adapter for PostgreSQL 18 + pgvector 0.8.6 using psycopg v3."""

    sut = SUTType.PGVECTOR

    def __init__(
        self,
        dsn: str = "postgresql://vdb_user:vdb_pass@127.0.0.1:5439/vdb_verify",
        table_name: str = "vdb_items",
        dim: int = 128,
        default_isolation: str = "READ COMMITTED",
    ) -> None:
        self.dsn = dsn
        self.table_name = table_name
        self.dim = dim
        self.default_isolation = default_isolation
        self._conn: Any = None

    def connect(self) -> None:
        import psycopg

        self._conn = psycopg.connect(self.dsn, autocommit=False)
        with self._conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        self._conn.commit()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def capabilities(self) -> ObservationCapabilities:
        return ObservationCapabilities(
            EXISTS=True, META=True, VEC=True, TAG=True, SEARCH=True, TIME=True
        )

    def reset_schema(
        self,
        profile: SearchProfile,
        index_params: dict[str, Any] | None = None,
    ) -> None:
        params = index_params or {}
        with self._conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {self.table_name};")
            cur.execute(
                f"""
                CREATE TABLE {self.table_name} (
                    id BIGINT PRIMARY KEY,
                    vector vector({self.dim}) NOT NULL,
                    version BIGINT NOT NULL,
                    partition_key BIGINT NOT NULL,
                    brand TEXT,
                    product_name TEXT,
                    category_id BIGINT,
                    stock_quantity BIGINT,
                    price DOUBLE PRECISION,
                    is_active BOOLEAN
                );
                """
            )
            cur.execute(
                f"CREATE INDEX idx_{self.table_name}_pk ON {self.table_name} (partition_key);"
            )
            if profile == SearchProfile.PROFILE_B_ANN:
                m = int(params.get("m", 16))
                ef_c = int(params.get("ef_construction", 64))
                cur.execute(
                    f"CREATE INDEX idx_{self.table_name}_hnsw ON {self.table_name} "
                    f"USING hnsw (vector vector_cosine_ops) WITH (m = {m}, ef_construction = {ef_c});"
                )
        self._conn.commit()

    def _begin_iso(self, cur: Any, consistency: dict[str, Any] | None) -> str:
        iso = str((consistency or {}).get("isolation_level", self.default_isolation)).upper()
        if iso not in {"READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"}:
            raise ValueError(f"Unsupported PostgreSQL isolation level: {iso}")
        cur.execute(f"SET TRANSACTION ISOLATION LEVEL {iso};")
        return iso

    def _handle_pg_error(self, exc: Exception) -> AdapterResult:
        if self._conn is not None:
            with suppress(Exception):
                self._conn.rollback()
        sqlstate = getattr(exc, "sqlstate", None)
        if sqlstate in {"40001", "40P01", "23505"}:
            return AdapterResult(
                status=OperationStatus.ABORTED,
                error_code=str(sqlstate),
                error_message=str(exc),
            )
        return AdapterResult(
            status=OperationStatus.INDETERMINATE,
            error_code=str(sqlstate) if sqlstate else type(exc).__name__,
            error_message=str(exc),
        )

    def insert(
        self,
        record: AbstractRecord,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                m = record.metadata
                cur.execute(
                    f"""
                    INSERT INTO {self.table_name}
                    (id, vector, version, partition_key, brand, product_name, category_id, stock_quantity, price, is_active)
                    VALUES (%s, %s::vector, %s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    (
                        record.id,
                        _vec_literal(record.vector),
                        record.version,
                        m.partition_key,
                        m.brand,
                        m.product_name,
                        m.category_id,
                        m.stock_quantity,
                        m.price,
                        m.is_active,
                    ),
                )
                cur.execute("SELECT pg_current_wal_lsn()::text;")
                lsn = cur.fetchone()[0]
            self._conn.commit()
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"committed": True},
                internal_version={"lsn": lsn},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def update_point_atomic(
        self,
        record: AbstractRecord,
        mode: str = "override",
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case A: Atomic single SQL upsert updating vector + metadata + version in one row."""
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                m = record.metadata
                cur.execute(
                    f"""
                    INSERT INTO {self.table_name}
                    (id, vector, version, partition_key, brand, product_name, category_id, stock_quantity, price, is_active)
                    VALUES (%s, %s::vector, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        vector = EXCLUDED.vector,
                        version = EXCLUDED.version,
                        partition_key = EXCLUDED.partition_key,
                        brand = EXCLUDED.brand,
                        product_name = EXCLUDED.product_name,
                        category_id = EXCLUDED.category_id,
                        stock_quantity = EXCLUDED.stock_quantity,
                        price = EXCLUDED.price,
                        is_active = EXCLUDED.is_active;
                    """,
                    (
                        record.id,
                        _vec_literal(record.vector),
                        record.version,
                        m.partition_key,
                        m.brand,
                        m.product_name,
                        m.category_id,
                        m.stock_quantity,
                        m.price,
                        m.is_active,
                    ),
                )
                cur.execute("SELECT pg_current_wal_lsn()::text;")
                lsn = cur.fetchone()[0]
            self._conn.commit()
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"committed": True, "mode": mode},
                internal_version={"lsn": lsn},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def update_vector_only(
        self,
        obj_id: int,
        vector: list[float],
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case B control: updates vector column alone in a separate transaction."""
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                cur.execute(
                    f"UPDATE {self.table_name} SET vector = %s::vector WHERE id = %s;",
                    (_vec_literal(vector), obj_id),
                )
            self._conn.commit()
            return AdapterResult(status=OperationStatus.OK, write_acknowledgement={"committed": True})
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def update_metadata_only(
        self,
        obj_id: int,
        metadata: MetadataRecord,
        version: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case B control: updates metadata & version alone in a separate transaction."""
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                cur.execute(
                    f"""
                    UPDATE {self.table_name}
                    SET version = %s, partition_key = %s, brand = %s, product_name = %s,
                        category_id = %s, stock_quantity = %s, price = %s, is_active = %s
                    WHERE id = %s;
                    """,
                    (
                        version,
                        metadata.partition_key,
                        metadata.brand,
                        metadata.product_name,
                        metadata.category_id,
                        metadata.stock_quantity,
                        metadata.price,
                        metadata.is_active,
                        obj_id,
                    ),
                )
            self._conn.commit()
            return AdapterResult(status=OperationStatus.OK, write_acknowledgement={"committed": True})
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def delete(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                cur.execute(f"DELETE FROM {self.table_name} WHERE id = %s;", (obj_id,))
            self._conn.commit()
            return AdapterResult(status=OperationStatus.OK, write_acknowledgement={"committed": True})
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def get_by_id(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                cur.execute(
                    f"""
                    SELECT id, vector::text, version, partition_key, brand, product_name,
                           category_id, stock_quantity, price, is_active
                    FROM {self.table_name}
                    WHERE id = %s;
                    """,
                    (obj_id,),
                )
                row = cur.fetchone()
            self._conn.commit()
            if row is None:
                return AdapterResult(status=OperationStatus.OK, outputs={"exists": False, "record": None})
            rec = {
                "id": int(row[0]),
                "vector": _parse_vec(row[1]),
                "version": int(row[2]),
                "metadata": {
                    "partition_key": int(row[3]),
                    "brand": row[4],
                    "product_name": row[5],
                    "category_id": row[6],
                    "stock_quantity": row[7],
                    "price": row[8],
                    "is_active": row[9],
                },
            }
            return AdapterResult(status=OperationStatus.OK, outputs={"exists": True, "record": rec})
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def query_exact(
        self,
        filter_expr: FilterExpr,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        where_sql, params = to_postgres_sql(filter_expr)
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                cur.execute(
                    f"SELECT id, version FROM {self.table_name} WHERE {where_sql} ORDER BY id ASC;",
                    params,
                )
                rows = cur.fetchall()
            self._conn.commit()
            return AdapterResult(
                status=OperationStatus.OK,
                outputs={"ids": [int(r[0]) for r in rows], "versions": {int(r[0]): int(r[1]) for r in rows}},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def _run_search(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None,
        consistency: dict[str, Any] | None,
        exact: bool,
    ) -> AdapterResult:
        q_lit = _vec_literal(query_vector)
        where_clause = ""
        params: list[Any] = [q_lit]
        if filter_expr is not None:
            w_sql, w_params = to_postgres_sql(filter_expr)
            where_clause = f"WHERE {w_sql}"
            params.extend(w_params)
        params.append(top_k)

        query_sql = (
            f"SELECT id, (vector <=> %s::vector) AS dist, version "
            f"FROM {self.table_name} {where_clause} "
            f"ORDER BY dist ASC, id ASC LIMIT %s;"
        )
        try:
            with self._conn.cursor() as cur:
                self._begin_iso(cur, consistency)
                if exact:
                    cur.execute("SET LOCAL enable_indexscan = off;")
                    cur.execute("SET LOCAL enable_bitmapscan = off;")
                else:
                    cfg = consistency or {}
                    if "hnsw_ef_search" in cfg:
                        cur.execute(f"SET LOCAL hnsw.ef_search = {int(cfg['hnsw_ef_search'])};")
                    if "iterative_scan" in cfg:
                        cur.execute(f"SET LOCAL hnsw.iterative_scan = '{cfg['iterative_scan']}';")
                    if "max_scan_tuples" in cfg:
                        cur.execute(f"SET LOCAL hnsw.max_scan_tuples = {int(cfg['max_scan_tuples'])};")

                cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query_sql}", params)
                plan = cur.fetchone()[0]
                cur.execute(query_sql, params)
                rows = cur.fetchall()
            self._conn.commit()
            return AdapterResult(
                status=OperationStatus.OK,
                outputs={
                    "ids": [int(r[0]) for r in rows],
                    "scores": [float(r[1]) for r in rows],
                    "versions": {int(r[0]): int(r[2]) for r in rows},
                },
                telemetry={"explain_plan": plan, "exact": exact},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_pg_error(exc)

    def search_exact(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None = None,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        return self._run_search(query_vector, top_k, filter_expr, consistency, exact=True)

    def search_ann(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None = None,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        return self._run_search(query_vector, top_k, filter_expr, consistency, exact=False)

    def collect_greybox_telemetry(self) -> dict[str, Any]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT pg_current_wal_lsn()::text;")
            lsn = cur.fetchone()[0]
            cur.execute("SELECT state, count(*) FROM pg_stat_activity GROUP BY state;")
            activity = {str(r[0]): int(r[1]) for r in cur.fetchall()}
            cur.execute("SHOW synchronous_commit;")
            sync_commit = cur.fetchone()[0]
            cur.execute("SHOW fsync;")
            fsync_val = cur.fetchone()[0]
        self._conn.commit()
        return {
            "wal_lsn": lsn,
            "pg_stat_activity": activity,
            "synchronous_commit": sync_commit,
            "fsync": fsync_val,
        }
