"""Unit tests for Phase 4: S1-S11 Suite, Novelty Positioning (8.2), 13 Artifacts, 7 Metrics & CLI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from vdb_verifier.adapters.base import AdapterResult, VectorDBAdapter
from vdb_verifier.core.models import (
    AbstractRecord,
    MetadataRecord,
    ObservationCapabilities,
    OperationStatus,
    SearchProfile,
    SUTType,
    VerdictLabel,
)
from vdb_verifier.faults.injector import FaultInjector
from vdb_verifier.filters.ast import FilterExpr, eval_filter
from vdb_verifier.oracle.ref_model_a import exact_top_k
from vdb_verifier.runner.executor import execute_dual_profile_campaign
from vdb_verifier.runner.packager import verify_13_artifacts
from vdb_verifier.scenarios.matrix import load_semantic_profile
from vdb_verifier.validation.novelty_cases import run_novelty_positioning_cases

PROFILES_DIR = Path(__file__).resolve().parents[1] / "profiles"


class _InMemoryAdapter(VectorDBAdapter):
    """Thread-safe in-memory reference adapter for deterministic S1-S11 verification."""

    sut = SUTType.PGVECTOR

    def __init__(self) -> None:
        self._store: dict[int, AbstractRecord] = {}

    def connect(self) -> None:
        pass

    def close(self) -> None:
        pass

    def reset_schema(self, profile: SearchProfile, index_params: dict[str, Any] | None = None) -> None:
        self._store.clear()

    def capabilities(self) -> ObservationCapabilities:
        return ObservationCapabilities()

    def insert(self, record: AbstractRecord, consistency: dict[str, Any] | None = None) -> AdapterResult:
        self._store[record.id] = record
        return AdapterResult(status=OperationStatus.OK, write_acknowledgement={"committed": True})

    def update_point_atomic(
        self, record: AbstractRecord, mode: str = "override", consistency: dict[str, Any] | None = None
    ) -> AdapterResult:
        self._store[record.id] = record
        return AdapterResult(status=OperationStatus.OK, write_acknowledgement={"committed": True})

    def update_vector_only(
        self, obj_id: int, vector: list[float], consistency: dict[str, Any] | None = None
    ) -> AdapterResult:
        if obj_id in self._store:
            cur = self._store[obj_id]
            self._store[obj_id] = AbstractRecord(
                id=obj_id, vector=vector, metadata=cur.metadata, version=cur.version
            )
        return AdapterResult(status=OperationStatus.OK)

    def update_metadata_only(
        self, obj_id: int, metadata: MetadataRecord, version: int, consistency: dict[str, Any] | None = None
    ) -> AdapterResult:
        if obj_id in self._store:
            cur = self._store[obj_id]
            self._store[obj_id] = AbstractRecord(
                id=obj_id, vector=cur.vector, metadata=metadata, version=version
            )
        return AdapterResult(status=OperationStatus.OK)

    def delete(self, obj_id: int, consistency: dict[str, Any] | None = None) -> AdapterResult:
        self._store.pop(obj_id, None)
        return AdapterResult(status=OperationStatus.OK)

    def get_by_id(self, obj_id: int, consistency: dict[str, Any] | None = None) -> AdapterResult:
        rec = self._store.get(obj_id)
        if rec is None:
            return AdapterResult(status=OperationStatus.OK, outputs={"exists": False, "record": None})
        return AdapterResult(
            status=OperationStatus.OK,
            outputs={
                "exists": True,
                "record": {
                    "id": rec.id,
                    "vector": rec.vector,
                    "version": rec.version,
                    "metadata": rec.metadata.model_dump(),
                },
            },
        )

    def query_exact(self, filter_expr: FilterExpr, consistency: dict[str, Any] | None = None) -> AdapterResult:
        ids = sorted(
            oid for oid, rec in self._store.items() if eval_filter(filter_expr, rec.metadata.to_filter_dict())
        )
        return AdapterResult(status=OperationStatus.OK, outputs={"ids": ids})

    def search_exact(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None = None,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        ids = exact_top_k(self._store, query_vector, top_k, filter_expr)
        return AdapterResult(status=OperationStatus.OK, outputs={"ids": ids})

    def search_ann(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None = None,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        return self.search_exact(query_vector, top_k, filter_expr, consistency)

    def collect_greybox_telemetry(self) -> dict[str, Any]:
        return {"engine": "in_memory_mock", "records": len(self._store)}


def test_novelty_positioning_all_three_cases_verified() -> None:
    cases = run_novelty_positioning_cases()
    assert len(cases) == 3
    assert all(c.our_advantage_verified for c in cases)


def test_dual_profile_campaign_s1_to_s11_and_13_artifacts(tmp_path: Path) -> None:
    profile = load_semantic_profile(PROFILES_DIR / "pgvector.profile.json")
    adapter = _InMemoryAdapter()
    injector = FaultInjector(dry_run=True)

    res = execute_dual_profile_campaign(
        adapter=adapter,
        profile=profile,
        scenarios=("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11"),
        workload_seed=2026,
        runs_root=tmp_path,
        injector=injector,
        target_container="vdb_pgvector",
        dim=16,
        k_runs_declared=16,
    )

    ok, missing = verify_13_artifacts(res.run_dir)
    assert ok is True
    assert missing == []
    assert res.metrics.violation_v_count == 0
    assert res.metrics.decisive_rate == 1.0
    assert res.metrics.fpr == 0.0
    assert res.metrics.fnr == 0.0
    assert "VIOLATION-V" in res.conclusion
    assert "Phụ lục A" in res.conclusion
    assert all(v.label == VerdictLabel.PASS for v in res.verdicts)
