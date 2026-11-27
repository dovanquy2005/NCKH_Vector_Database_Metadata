"""Unit tests for Task 2.1: Differential cross-check of Reference Model A vs. Model B."""

from __future__ import annotations

from vdb_verifier.core.models import AbstractRecord, MetadataRecord
from vdb_verifier.oracle.ref_model_a import exact_top_k
from vdb_verifier.validation.differential import run_differential_check


def test_differential_models_100_percent_agreement() -> None:
    res = run_differential_check(num_traces=60, base_seed=2026)
    assert res.traces_tested == 60
    assert res.disagreements == []
    assert res.agreement_rate == 1.0


def test_exact_top_k_tie_breaks_deterministically_by_ascending_id() -> None:
    vec = [1.0, 0.0, 0.0, 0.0]
    meta = MetadataRecord(partition_key=0, brand="Alpha", is_active=True, price=10.0)
    snap = {
        30: AbstractRecord(id=30, vector=vec, metadata=meta, version=1),
        10: AbstractRecord(id=10, vector=vec, metadata=meta, version=1),
        20: AbstractRecord(id=20, vector=vec, metadata=meta, version=1),
    }
    assert exact_top_k(snap, query_vector=vec, top_k=2) == [10, 20]
