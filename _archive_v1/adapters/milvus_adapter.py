"""Milvus 2.6.x Adapter with Consistency Levels (Strong/Bounded/Session/Eventually) & GuaranteeTs.

Aligned with Table 8c (MV-01..MV-07), Table 11, Table 12, and Appendix B.3.
"""

from __future__ import annotations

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
from vdb_verifier.filters.translators import to_milvus_expr

ALL_OUTPUT_FIELDS = [
    "id",
    "vector",
    "version",
    "partition_key",
    "brand",
    "product_name",
    "category_id",
    "stock_quantity",
    "price",
    "is_active",
]


class MilvusAdapter(VectorDBAdapter):
    """Adapter for Milvus 2.6.x using pymilvus MilvusClient."""

    sut = SUTType.MILVUS

    def __init__(
        self,
        uri: str = "http://127.0.0.1:19530",
        collection_name: str = "vdb_items",
        dim: int = 128,
        default_consistency: str = "Strong",
    ) -> None:
        self.uri = uri
        self.collection_name = collection_name
        self.dim = dim
        self.default_consistency = default_consistency
        self._client: Any = None

    def connect(self) -> None:
        from pymilvus import MilvusClient

        self._client = MilvusClient(uri=self.uri)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def capabilities(self) -> ObservationCapabilities:
        return ObservationCapabilities(
            EXISTS=True, META=True, VEC=True, TAG=True, SEARCH=True, TIME=True
        )

    def reset_schema(
        self,
        profile: SearchProfile,
        index_params: dict[str, Any] | None = None,
    ) -> None:
        from pymilvus import DataType

        params = index_params or {}
        if self._client.has_collection(self.collection_name):
            self._client.drop_collection(self.collection_name)

        schema = self._client.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("id", DataType.INT64, is_primary=True)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=self.dim)
        schema.add_field("version", DataType.INT64)
        schema.add_field("partition_key", DataType.INT64)
        schema.add_field("brand", DataType.VARCHAR, max_length=128, nullable=True)
        schema.add_field("product_name", DataType.VARCHAR, max_length=256, nullable=True)
        schema.add_field("category_id", DataType.INT64, nullable=True)
        schema.add_field("stock_quantity", DataType.INT64, nullable=True)
        schema.add_field("price", DataType.DOUBLE, nullable=True)
        schema.add_field("is_active", DataType.BOOL, nullable=True)

        idx = self._client.prepare_index_params()
        if profile == SearchProfile.PROFILE_A_EXACT:
            idx.add_index(field_name="vector", index_type="FLAT", metric_type="COSINE")
        else:
            idx.add_index(
                field_name="vector",
                index_type="HNSW",
                metric_type="COSINE",
                params={
                    "M": int(params.get("M", 16)),
                    "efConstruction": int(params.get("efConstruction", 100)),
                },
            )

        self._client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
            index_params=idx,
            consistency_level=self.default_consistency,
        )
        self._client.load_collection(self.collection_name)

    def _entity_dict(self, record: AbstractRecord) -> dict[str, Any]:
        m = record.metadata
        return {
            "id": record.id,
            "vector": record.vector,
            "version": record.version,
            "partition_key": m.partition_key,
            "brand": m.brand,
            "product_name": m.product_name,
            "category_id": m.category_id,
            "stock_quantity": m.stock_quantity,
            "price": m.price,
            "is_active": m.is_active,
        }

    def insert(
        self,
        record: AbstractRecord,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """MV-01: Insert does NOT auto-deduplicate PK; use update_point_atomic (Upsert) for updates."""
        try:
            res = self._client.insert(
                collection_name=self.collection_name,
                data=[self._entity_dict(record)],
            )
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"insert_count": res.get("insert_count", 1)},
                internal_version={"mutation_timestamp": res.get("timestamp")},
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

    def update_point_atomic(
        self,
        record: AbstractRecord,
        mode: str = "override",
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case A: Single-entity Upsert DML (override vs merge/partial_update per MV-05)."""
        try:
            kwargs: dict[str, Any] = {
                "collection_name": self.collection_name,
                "data": [self._entity_dict(record)],
            }
            if mode == "merge":
                kwargs["partial_update"] = True
            res = self._client.upsert(**kwargs)
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"upsert_count": res.get("upsert_count", 1), "mode": mode},
                internal_version={"mutation_timestamp": res.get("timestamp")},
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

    def update_vector_only(
        self,
        obj_id: int,
        vector: list[float],
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case B control: partial_update vector alone."""
        try:
            res = self._client.upsert(
                collection_name=self.collection_name,
                data=[{"id": obj_id, "vector": vector}],
                partial_update=True,
            )
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"upsert_count": res.get("upsert_count", 1)},
                internal_version={"mutation_timestamp": res.get("timestamp")},
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

    def update_metadata_only(
        self,
        obj_id: int,
        metadata: MetadataRecord,
        version: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case B control: partial_update metadata + version alone."""
        try:
            row = metadata.model_dump()
            row["id"] = obj_id
            row["version"] = version
            res = self._client.upsert(
                collection_name=self.collection_name,
                data=[row],
                partial_update=True,
            )
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"upsert_count": res.get("upsert_count", 1)},
                internal_version={"mutation_timestamp": res.get("timestamp")},
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

    def delete(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        try:
            res = self._client.delete(collection_name=self.collection_name, ids=[obj_id])
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"delete_count": res.get("delete_count", 1)},
                internal_version={"mutation_timestamp": res.get("timestamp")},
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

    def _read_consistency(self, consistency: dict[str, Any] | None) -> str:
        return str((consistency or {}).get("consistency_level", self.default_consistency))

    def get_by_id(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        level = self._read_consistency(consistency)
        try:
            rows = self._client.query(
                collection_name=self.collection_name,
                filter=f"id == {int(obj_id)}",
                output_fields=ALL_OUTPUT_FIELDS,
                consistency_level=level,
            )
            if not rows:
                return AdapterResult(status=OperationStatus.OK, outputs={"exists": False, "record": None})
            r = rows[0]
            return AdapterResult(
                status=OperationStatus.OK,
                outputs={
                    "exists": True,
                    "record": {
                        "id": int(r["id"]),
                        "vector": [float(x) for x in r["vector"]],
                        "version": int(r["version"]),
                        "metadata": {
                            "partition_key": r["partition_key"],
                            "brand": r.get("brand"),
                            "product_name": r.get("product_name"),
                            "category_id": r.get("category_id"),
                            "stock_quantity": r.get("stock_quantity"),
                            "price": r.get("price"),
                            "is_active": r.get("is_active"),
                        },
                    },
                },
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

    def query_exact(
        self,
        filter_expr: FilterExpr,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        level = self._read_consistency(consistency)
        expr = to_milvus_expr(filter_expr)
        try:
            rows = self._client.query(
                collection_name=self.collection_name,
                filter=expr,
                output_fields=["id", "version"],
                consistency_level=level,
            )
            ids = sorted(int(r["id"]) for r in rows)
            versions = {int(r["id"]): int(r["version"]) for r in rows}
            return AdapterResult(status=OperationStatus.OK, outputs={"ids": ids, "versions": versions})
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

    def _run_search(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None,
        consistency: dict[str, Any] | None,
        exact: bool,
    ) -> AdapterResult:
        cfg = consistency or {}
        level = self._read_consistency(cfg)
        expr = to_milvus_expr(filter_expr) if filter_expr is not None else ""
        search_params: dict[str, Any] = {"metric_type": "COSINE"}
        if not exact:
            search_params["params"] = {"ef": int(cfg.get("ef", 64))}
        try:
            hits = self._client.search(
                collection_name=self.collection_name,
                data=[query_vector],
                limit=top_k,
                filter=expr,
                output_fields=["version"],
                search_params=search_params,
                consistency_level=level,
            )[0]
            return AdapterResult(
                status=OperationStatus.OK,
                outputs={
                    "ids": [int(h["id"]) for h in hits],
                    "scores": [float(h["distance"]) for h in hits],
                    "versions": {int(h["id"]): h.get("entity", {}).get("version") for h in hits},
                },
                telemetry={"exact": exact, "consistency_level": level},
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(
                status=OperationStatus.INDETERMINATE,
                error_code=type(exc).__name__,
                error_message=str(exc),
            )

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
        load_state = self._client.get_load_state(self.collection_name)
        stats = self._client.get_collection_stats(self.collection_name)
        return {
            "load_state": str(load_state),
            "collection_stats": stats,
        }
