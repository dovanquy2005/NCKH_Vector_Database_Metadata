"""Unit tests for Task 2.2, 2.3, 2.4: Five-Gate Oracle, P8 Linearizability Checker, and ddmin."""

from __future__ import annotations

import pytest

from vdb_verifier.core.models import (
    ClaimProvenance,
    ObservationCapabilities,
    OperationStatus,
    OperationType,
    TraceEntry,
    VerdictLabel,
)
from vdb_verifier.oracle.delta_debug import ddmin_trace
from vdb_verifier.oracle.five_gate import evaluate_five_gates, jaccard_stability, recall_at_k
from vdb_verifier.oracle.linearizability import check_per_key_linearizability


def _op(
    op_id: int,
    oid: int | list[int],
    op_type: OperationType,
    inv: int,
    resp: int,
    status: OperationStatus = OperationStatus.OK,
    ver: int | None = None,
    exists: bool | None = None,
    tag_obs: int | None = None,
) -> TraceEntry:
    return TraceEntry(
        Experiment_ID="exp-p8",
        Database_Config_ID="a" * 64,
        Workload_Seed=1,
        Client_ID="c0",
        Session_ID="s0",
        Operation_ID=op_id,
        Object_ID=oid,
        Operation_Type=op_type,
        Invoke_TS=inv,
        Response_TS=resp,
        Operation_Status=status,
        Inputs={"version": ver} if ver is not None else {},
        Outputs={"exists": exists} if exists is not None else {},
        Observed_Version={"tag_obs": tag_obs} if tag_obs is not None else {},
    )


def test_jaccard_and_recall_formulas() -> None:
    assert jaccard_stability([1, 2, 3], [2, 3, 4]) == pytest.approx(2 / 4)
    assert jaccard_stability([], []) == 1.0
    assert recall_at_k([1, 2], [1, 2, 3], eligible_count=5, k=3) == pytest.approx(2 / 3)
    assert recall_at_k([1, 2], [1, 2], eligible_count=2, k=10) == pytest.approx(1.0)


def test_five_gate_ann_filter_bypass_vs_recall_miss() -> None:
    w = _op(1, 1, OperationType.DELETE, 10, 20)
    q = _op(2, [1, 2, 3], OperationType.SEARCH_ANN, 30, 40)

    # Gate 4: ANN returns bad id=99 not in eligible_ids_ref -> VIOLATION-V
    res_bad = evaluate_five_gates(
        verdict_id="V1",
        config_hash="a" * 64,
        run_id="r1",
        case_id="S3",
        profile_id="pgvector-18-0.8.6-primary",
        evidence_ids=["E04"],
        atomic_scope="SQL Row",
        provenance=ClaimProvenance.VENDOR,
        write_op=w,
        query_op=q,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=True,
        target_id=1,
        stage1_exact_ids=[2, 3],
        stage1_target_still_violates=False,
        eligible_ids_ref={2, 3, 4},
        ann_topk_q1=[2, 99],
        top_k=2,
    )
    assert res_bad.gate_stopped == 4
    assert res_bad.verdict.label == VerdictLabel.VIOLATION_V

    # Gate 4: ANN misses id=3 -> PASS + ann_recall_miss=True + Recall@2=0.5
    res_miss = evaluate_five_gates(
        verdict_id="V2",
        config_hash="a" * 64,
        run_id="r1",
        case_id="S3",
        profile_id="pgvector-18-0.8.6-primary",
        evidence_ids=["E04"],
        atomic_scope="SQL Row",
        provenance=ClaimProvenance.VENDOR,
        write_op=w,
        query_op=q,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=True,
        target_id=1,
        stage1_exact_ids=[2, 3],
        stage1_target_still_violates=False,
        eligible_ids_ref={2, 3, 4},
        ann_topk_q1=[2],
        top_k=2,
    )
    assert res_miss.gate_stopped == 4
    assert res_miss.verdict.label == VerdictLabel.PASS
    assert res_miss.ann_recall_miss is True
    assert res_miss.recall_k == pytest.approx(0.5)


def test_p8_linearizability_concurrent_valid_invalid_unknown_and_forbids_ann() -> None:
    # Concurrent write v1 [10, 40] and GET [20, 30] seeing v1 -> valid linearization
    valid_hist = [
        _op(1, 1, OperationType.INSERT, 10, 40, ver=1),
        _op(2, 1, OperationType.GET, 20, 30, exists=True, tag_obs=1),
    ]
    rep_ok = check_per_key_linearizability(valid_hist)
    assert rep_ok.overall_label == VerdictLabel.PASS

    # Non-linearizable: v2 finishes at 40, GET starts at 50 and sees stale v1 -> VIOLATION-V
    bad_hist = [
        _op(1, 1, OperationType.INSERT, 10, 20, ver=1),
        _op(2, 1, OperationType.UPDATE_OBJECT, 30, 40, ver=2),
        _op(3, 1, OperationType.GET, 50, 60, exists=True, tag_obs=1),
    ]
    rep_bad = check_per_key_linearizability(bad_hist)
    assert rep_bad.overall_label == VerdictLabel.VIOLATION_V

    # Budget exhaustion (max_states=1 on multi-op history) -> MUST return UNKNOWN
    rep_unk = check_per_key_linearizability(bad_hist, max_states=1)
    assert rep_unk.overall_label == VerdictLabel.UNKNOWN

    # Multi-key SEARCH_ANN must be rejected
    with pytest.raises(ValueError, match="SEARCH_ANN"):
        check_per_key_linearizability([_op(1, [1, 2], OperationType.SEARCH_ANN, 10, 20)])


def test_delta_debugging_minimizes_trace() -> None:
    # 10 operations, only op_id=4 and op_id=8 are needed to reproduce the bug
    trace = [_op(i, 1, OperationType.GET, i * 10, i * 10 + 5, exists=True, tag_obs=1) for i in range(1, 11)]

    def reproduces(sub: list[TraceEntry]) -> bool:
        ids = {e.operation_id for e in sub}
        return {4, 8}.issubset(ids)

    minimized = ddmin_trace(trace, reproduces)
    assert [e.operation_id for e in minimized] == [4, 8]
