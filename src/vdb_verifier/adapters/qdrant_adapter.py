"""Qdrant 1.19.x Adapter with Consistency Knobs (wait, WCF, ordering, read_consistency) & Telemetry.

Aligned with Table 8b (QD-01..QD-08), Table 11, Table 12, and Appendix B.2.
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
from vdb_verifier.filters.translators import to_qdrant_filter


class QdrantAdapter(VectorDBAdapter):
    """Adapter for Qdrant 1.19.x (standalone and 3-node cluster)."""

    sut = SUTType.QDRANT

    def __init__(
        self,
        url: str = "http://127.0.0.1:6333",
        collection_name: str = "vdb_items",
        dim: int = 128,
        timeout: float = 10.0,
    ) -> None:
        self.url = url.rstrip("/")
        self.collection_name = collection_name
        self.dim = dim
        self.timeout = timeout
        self._client: Any = None

    def connect(self) -> None:
        from qdrant_client import QdrantClient

        self._client = QdrantClient(url=self.url, timeout=self.timeout)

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
        from qdrant_client.models import Distance, HnswConfigDiff, PayloadSchemaType, VectorParams

        params = index_params or {}
        if self._client.collection_exists(self.collection_name):
            self._client.delete_collection(self.collection_name)

        hnsw_cfg = None
        if profile == SearchProfile.PROFILE_B_ANN:
            hnsw_cfg = HnswConfigDiff(
                m=int(params.get("m", 16)),
                ef_construct=int(params.get("ef_construct", 100)),
            )

        self._client.create_collection(
            collection_name=self.collection_name,
            vectors_config=VectorParams(size=self.dim, distance=Distance.COSINE),
            hnsw_config=hnsw_cfg,
            replication_factor=int(params.get("replication_factor", 1)),
            shard_number=int(params.get("shard_number", 1)),
            write_consistency_factor=int(params.get("write_consistency_factor", 1)),
        )

        # Create payload indexes for Canonical Filter Subset fields (Table 12)
        schema_map = {
            "partition_key": PayloadSchemaType.INTEGER,
            "brand": PayloadSchemaType.KEYWORD,
            "category_id": PayloadSchemaType.INTEGER,
            "price": PayloadSchemaType.FLOAT,
            "is_active": PayloadSchemaType.BOOL,
            "version": PayloadSchemaType.INTEGER,
        }
        for field_name, field_type in schema_map.items():
            self._client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=field_type,
                wait=True,
            )

    def _write_kwargs(self, consistency: dict[str, Any] | None) -> dict[str, Any]:
        from qdrant_client.models import WriteOrdering

        cfg = consistency or {}
        kwargs: dict[str, Any] = {"wait": bool(cfg.get("wait", True))}
        if "ordering" in cfg:
            kwargs["ordering"] = WriteOrdering(str(cfg["ordering"]).lower())
        return kwargs

    def _handle_qdrant_write_error(self, exc: Exception) -> AdapterResult:
        """QD-05: Write error / WCF failure / timeout MUST map to INDETERMINATE (possible partial apply)."""
        return AdapterResult(
            status=OperationStatus.INDETERMINATE,
            error_code=type(exc).__name__,
            error_message=str(exc),
        )

    def _payload_from_record(self, record: AbstractRecord) -> dict[str, Any]:
        payload = record.metadata.model_dump()
        payload["version"] = record.version
        return payload

    def insert(
        self,
        record: AbstractRecord,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        return self.update_point_atomic(record, mode="override", consistency=consistency)

    def update_point_atomic(
        self,
        record: AbstractRecord,
        mode: str = "override",
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case A: Single-point Upsert containing ID + vector + payload (QD-01)."""
        from qdrant_client.models import PointStruct

        try:
            wk = self._write_kwargs(consistency)
            res = self._client.upsert(
                collection_name=self.collection_name,
                points=[
                    PointStruct(
                        id=record.id,
                        vector=record.vector,
                        payload=self._payload_from_record(record),
                    )
                ],
                **wk,
            )
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"status": str(res.status), "wait": wk["wait"]},
                internal_version={"operation_id": res.operation_id},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_qdrant_write_error(exc)

    def update_vector_only(
        self,
        obj_id: int,
        vector: list[float],
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case B control: updates vector alone without touching payload."""
        from qdrant_client.models import PointVectors

        try:
            wk = self._write_kwargs(consistency)
            res = self._client.update_vectors(
                collection_name=self.collection_name,
                points=[PointVectors(id=obj_id, vector=vector)],
                **wk,
            )
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"status": str(res.status), "wait": wk["wait"]},
                internal_version={"operation_id": res.operation_id},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_qdrant_write_error(exc)

    def update_metadata_only(
        self,
        obj_id: int,
        metadata: MetadataRecord,
        version: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Case B control: updates payload alone without touching vector."""
        try:
            wk = self._write_kwargs(consistency)
            payload = metadata.model_dump()
            payload["version"] = version
            res = self._client.set_payload(
                collection_name=self.collection_name,
                payload=payload,
                points=[obj_id],
                **wk,
            )
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"status": str(res.status), "wait": wk["wait"]},
                internal_version={"operation_id": res.operation_id},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_qdrant_write_error(exc)

    def delete(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        from qdrant_client.models import PointIdsList

        try:
            wk = self._write_kwargs(consistency)
            res = self._client.delete(
                collection_name=self.collection_name,
                points_selector=PointIdsList(points=[obj_id]),
                **wk,
            )
            return AdapterResult(
                status=OperationStatus.OK,
                write_acknowledgement={"status": str(res.status), "wait": wk["wait"]},
                internal_version={"operation_id": res.operation_id},
            )
        except Exception as exc:  # noqa: BLE001
            return self._handle_qdrant_write_error(exc)

    def get_by_id(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        cfg = consistency or {}
        try:
            pts = self._client.retrieve(
                collection_name=self.collection_name,
                ids=[obj_id],
                with_payload=True,
                with_vectors=True,
                consistency=cfg.get("read_consistency"),
            )
            if not pts:
                return AdapterResult(status=OperationStatus.OK, outputs={"exists": False, "record": None})
            p = pts[0]
            payload = dict(p.payload or {})
            ver = payload.pop("version", None)
            return AdapterResult(
                status=OperationStatus.OK,
                outputs={
                    "exists": True,
                    "record": {
                        "id": int(p.id),
                        "vector": list(p.vector) if p.vector is not None else [],
                        "version": ver,
                        "metadata": payload,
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
        from qdrant_client.models import Filter

        cfg = consistency or {}
        qf = Filter.model_validate(to_qdrant_filter(filter_expr))
        try:
            ids: list[int] = []
            versions: dict[int, int | None] = {}
            offset = None
            while True:
                batch, offset = self._client.scroll(
                    collection_name=self.collection_name,
                    scroll_filter=qf,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                    consistency=cfg.get("read_consistency"),
                )
                for p in batch:
                    pid = int(p.id)
                    ids.append(pid)
                    versions[pid] = (p.payload or {}).get("version")
                if offset is None:
                    break
            ids.sort()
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
        from qdrant_client.models import Filter, SearchParams

        cfg = consistency or {}
        qf = Filter.model_validate(to_qdrant_filter(filter_expr)) if filter_expr is not None else None
        sp = SearchParams(
            exact=exact,
            hnsw_ef=int(cfg["hnsw_ef"]) if (not exact and "hnsw_ef" in cfg) else None,
        )
        try:
            resp = self._client.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                query_filter=qf,
                limit=top_k,
                search_params=sp,
                with_payload=True,
                consistency=cfg.get("read_consistency"),
            )
            pts = resp.points
            return AdapterResult(
                status=OperationStatus.OK,
                outputs={
                    "ids": [int(p.id) for p in pts],
                    "scores": [float(p.score) for p in pts],
                    "versions": {int(p.id): (p.payload or {}).get("version") for p in pts},
                },
                telemetry={"exact": exact, "read_consistency": cfg.get("read_consistency")},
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
        import httpx

        with httpx.Client(timeout=5.0) as http:
            telem = http.get(f"{self.url}/telemetry").json()
            col = http.get(f"{self.url}/collections/{self.collection_name}").json()
        return {
            "qdrant_telemetry": telem.get("result", {}),
            "collection_optimizer": col.get("result", {}).get("optimizer_status"),
            "segments_count": col.get("result", {}).get("segments_count"),
            "points_count": col.get("result", {}).get("points_count"),
        }
