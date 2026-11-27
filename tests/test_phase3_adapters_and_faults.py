"""Unit tests for Phase 3: Adapter contracts, error mapping, FaultInjector, and Pilot calibration."""

from __future__ import annotations

import json
from pathlib import Path

from vdb_verifier.adapters.milvus_adapter import MilvusAdapter
from vdb_verifier.adapters.pgvector_adapter import PgVectorAdapter
from vdb_verifier.adapters.qdrant_adapter import QdrantAdapter
from vdb_verifier.core.models import OperationStatus, SUTType
from vdb_verifier.faults.injector import FaultInjector
from vdb_verifier.runner.pilot import freeze_test_manifest, run_pilot_calibration


class _FakePgError(Exception):
    def __init__(self, sqlstate: str, msg: str = "serialization failure") -> None:
        super().__init__(msg)
        self.sqlstate = sqlstate


def test_adapter_metadata_and_error_classification() -> None:
    pg = PgVectorAdapter()
    qd = QdrantAdapter()
    mv = MilvusAdapter()

    assert pg.sut == SUTType.PGVECTOR
    assert qd.sut == SUTType.QDRANT
    assert mv.sut == SUTType.MILVUS

    # PG-02: SQLSTATE 40001 MUST map to ABORTED, network/unknown error -> INDETERMINATE
    res_abort = pg._handle_pg_error(_FakePgError("40001"))
    assert res_abort.status == OperationStatus.ABORTED
    assert res_abort.error_code == "40001"

    res_net = pg._handle_pg_error(TimeoutError("connection reset"))
    assert res_net.status == OperationStatus.INDETERMINATE

    # QD-05: Qdrant write error / WCF failure MUST map to INDETERMINATE (never ABORTED)
    res_qd = qd._handle_qdrant_write_error(RuntimeError("write consistency factor not satisfied"))
    assert res_qd.status == OperationStatus.INDETERMINATE


def test_fault_injector_dry_run_and_schedule_artifact(tmp_path: Path) -> None:
    inj = FaultInjector(dry_run=True)
    e1 = inj.graceful_restart("vdb_pgvector")
    e2 = inj.abrupt_crash("vdb_pgvector")
    e3 = inj.partition_container("vdb_qdrant_node2")
    e4 = inj.heal_partition("vdb_qdrant_node2")
    e5 = inj.inject_toxiproxy_timeout("qdrant_proxy", timeout_ms=3000)

    assert all(e.success for e in (e1, e2, e3, e4, e5))
    sched_file = inj.save_schedule(tmp_path / "seed_scheduler_fault_schedule.json", workload_seed=42)
    data = json.loads(sched_file.read_text(encoding="utf-8"))
    assert data["workload_seed"] == 42
    assert len(data["events"]) == 5


def test_pilot_calibration_and_manifest_freeze(tmp_path: Path) -> None:
    # Simulate 4 pilot runs with zero false positives -> rho=0.0, DEFF=1.0
    pilot_outcomes = [[0] * 500 for _ in range(4)]
    ann_pairs = [
        ([1, 2, 3, 4], [1, 2, 3, 5], [1, 2, 3, 4], 4),
    ]
    ws = run_pilot_calibration(
        pilot_cluster_outcomes=pilot_outcomes,
        ann_pairs=ann_pairs,
        alpha=0.05,
        target_p=0.01,
        cluster_size_m=500,
    )
    assert ws.n_ind == 299
    assert ws.deff == 1.0
    assert ws.k_runs == 1
    assert ws.mutation_sensitivity == 1.0
    assert ws.checker_unknown_ceiling_ops >= 8
    assert ws.ann_baseline_recall_at_k == 0.75

    manifest_path = freeze_test_manifest(
        tmp_path / "test-manifest.json",
        worksheet=ws,
        hnsw_params={
            "pgvector": {"m": 16, "ef_construction": 64, "hnsw_ef_search": 40},
            "qdrant": {"m": 16, "ef_construct": 100, "hnsw_ef": 64},
            "milvus": {"M": 16, "efConstruction": 100, "ef": 64},
        },
    )
    loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert loaded["pilot_worksheet_c2"]["n_ind"] == 299
    assert set(loaded["hnsw_params_by_sut"].keys()) == {"pgvector", "qdrant", "milvus"}
