"""Synthetic Ground-Truth Corpora C1-C4 for Quantitative Verifier Validation (RQ2).

Aligned with Section 8.1 Layer 2:
- C1: Valid Atomic / SERIALIZABLE (incl. SQLSTATE 40001 aborts) -> MUST PASS (controls FPR)
- C2: Injected Torn Object / Filter Bypass / Stale Delete / Non-Linearizable -> MUST VIOLATION (controls FNR)
- C3: Legitimate Stale Reads (Eventual/Bounded/wait=false) & ANN Drift -> MUST PASS (controls FPR)
- C4: Ambiguous Timeouts / WCF Errors -> MUST INDETERMINATE
"""

from __future__ import annotations

from dataclasses import dataclass

from vdb_verifier.core.generator import generate_record
from vdb_verifier.core.models import (
    ClaimProvenance,
    ObservationCapabilities,
    OperationStatus,
    OperationType,
    TraceEntry,
    VerdictLabel,
)
from vdb_verifier.filters.ast import Eq, FilterExpr
from vdb_verifier.oracle.five_gate import evaluate_five_gates
from vdb_verifier.oracle.linearizability import check_per_key_linearizability
from vdb_verifier.oracle.ref_model_a import check_trace_model_a


@dataclass(slots=True)
class CorpusEvalSummary:
    c1_total: int
    c1_false_positives: int
    c2_total: int
    c2_false_negatives: int
    c3_total: int
    c3_false_positives: int
    c4_total: int
    c4_correct_indeterminate: int

    @property
    def fpr(self) -> float:
        neg_total = self.c1_total + self.c3_total
        return 0.0 if neg_total == 0 else (self.c1_false_positives + self.c3_false_positives) / neg_total

    @property
    def fnr(self) -> float:
        return 0.0 if self.c2_total == 0 else self.c2_false_negatives / self.c2_total

    @property
    def c4_accuracy(self) -> float:
        return 1.0 if self.c4_total == 0 else self.c4_correct_indeterminate / self.c4_total


def _mk_entry(
    op_id: int,
    oid: int | list[int],
    op_type: OperationType,
    inv: int,
    resp: int,
    status: OperationStatus = OperationStatus.OK,
    inputs: dict | None = None,
    outputs: dict | None = None,
    obs: dict | None = None,
    cons: dict | None = None,
) -> TraceEntry:
    return TraceEntry(
        Experiment_ID="corpus-val",
        Database_Config_ID="f" * 64,
        Workload_Seed=777,
        Client_ID="c1",
        Session_ID="s1",
        Operation_ID=op_id,
        Object_ID=oid,
        Operation_Type=op_type,
        Invoke_TS=inv,
        Response_TS=resp,
        Consistency_Level=cons or {},
        Operation_Status=status,
        Inputs=inputs or {},
        Outputs=outputs or {},
        Observed_Version=obs or {},
    )


def evaluate_corpora_c1_c4() -> CorpusEvalSummary:
    """Run the Verifier (Model A + Five-Gate + P8 Checker) on all C1-C4 ground-truth cases."""
    rec1_v1 = generate_record(1, version=1, workload_seed=777, dim=16, allow_nulls=False)
    rec1_v1.metadata.is_active = True
    rec1_v2 = generate_record(1, version=2, workload_seed=777, dim=16, allow_nulls=False)
    rec1_v2.metadata.is_active = False

    # --- C1: Valid Atomic / SERIALIZABLE (with legitimate SQLSTATE 40001 abort) ---
    c1_cases: list[VerdictLabel] = []
    # C1.1: Insert v1, Aborted update v2 (40001), Get returns v1
    t_c1_1 = [
        _mk_entry(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec1_v1.model_dump(), "version": 1}),
        _mk_entry(2, 1, OperationType.UPDATE_OBJECT, 30, 40, status=OperationStatus.ABORTED, inputs={"record": rec1_v2.model_dump(), "version": 2}),
        _mk_entry(3, 1, OperationType.GET, 50, 60, outputs={"exists": True}, obs={"v_ver": 1, "m_ver": 1, "tag_obs": 1}),
    ]
    c1_cases.append(check_trace_model_a(t_c1_1).overall_label)
    # C1.2: Valid per-key linearizable concurrent read/write
    c1_cases.append(check_per_key_linearizability(t_c1_1).overall_label)

    # --- C2: Injected Violations (Torn Object, Filter Bypass, Stale Delete, Non-Linearizable) ---
    c2_cases: list[VerdictLabel] = []
    # C2.1: Torn object (v_ver=2, m_ver=1)
    t_c2_torn = [
        _mk_entry(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec1_v1.model_dump(), "version": 1}),
        _mk_entry(2, 1, OperationType.UPDATE_OBJECT, 30, 40, inputs={"record": rec1_v2.model_dump(), "version": 2}),
        _mk_entry(3, 1, OperationType.GET, 50, 60, outputs={"exists": True}, obs={"v_ver": 2, "m_ver": 1, "tag_obs": 2}),
    ]
    c2_cases.append(check_trace_model_a(t_c2_torn).overall_label)

    # C2.2: Filter bypass on SEARCH_ANN (id=1 is_active=False returned for is_active==True)
    f_active: dict[int, FilterExpr] = {3: Eq("is_active", True)}
    t_c2_filter = [
        _mk_entry(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec1_v2.model_dump(), "version": 2}),
        _mk_entry(3, [1], OperationType.SEARCH_ANN, 30, 40, outputs={"ids": [1]}),
    ]
    c2_cases.append(check_trace_model_a(t_c2_filter, filters_by_op=f_active).overall_label)

    # C2.3: Stale delete via Five-Gate Stage 1
    w_del = _mk_entry(1, 1, OperationType.DELETE, 10, 20)
    q_after = _mk_entry(2, [1], OperationType.SEARCH_EXACT, 30, 40, outputs={"ids": [1]})
    fg_c2 = evaluate_five_gates(
        verdict_id="C2-DEL",
        config_hash="f" * 64,
        run_id="r1",
        case_id="S4",
        profile_id="pgvector-18-0.8.6-primary",
        evidence_ids=["E01", "E02"],
        atomic_scope="SQL Row",
        provenance=ClaimProvenance.VENDOR,
        write_op=w_del,
        query_op=q_after,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=True,
        target_id=1,
        stage1_exact_ids=[1],
        stage1_target_still_violates=True,
        eligible_ids_ref=set(),
    )
    c2_cases.append(fg_c2.verdict.label)

    # C2.4: Non-linearizable read (read sees old v1 strictly after v2 completed)
    t_c2_lin = [
        _mk_entry(1, 1, OperationType.INSERT, 10, 20, inputs={"version": 1}),
        _mk_entry(2, 1, OperationType.UPDATE_OBJECT, 30, 40, inputs={"version": 2}),
        _mk_entry(3, 1, OperationType.GET, 50, 60, outputs={"exists": True}, obs={"tag_obs": 1}),
    ]
    c2_cases.append(check_per_key_linearizability(t_c2_lin).overall_label)

    # --- C3: Legitimate Stale Reads (wait=false/Bounded) & ANN Recall Miss / Top-K Drift ---
    c3_cases: list[VerdictLabel] = []
    # C3.1: Qdrant wait=false stale read -> Gate 2 PASS
    fg_c3_stale = evaluate_five_gates(
        verdict_id="C3-STALE",
        config_hash="f" * 64,
        run_id="r1",
        case_id="S4",
        profile_id="qdrant-1.19-cluster",
        evidence_ids=["E07"],
        atomic_scope="Point Op",
        provenance=ClaimProvenance.VENDOR,
        write_op=w_del,
        query_op=q_after,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=False,  # wait=false / Bounded
        target_id=1,
        stage1_exact_ids=[1],
        stage1_target_still_violates=True,
        eligible_ids_ref=set(),
    )
    c3_cases.append(fg_c3_stale.verdict.label)

    # C3.2: ANN Recall Miss -> Gate 4 PASS (not consistency bug)
    fg_c3_miss = evaluate_five_gates(
        verdict_id="C3-RECALL-MISS",
        config_hash="f" * 64,
        run_id="r1",
        case_id="S3",
        profile_id="milvus-2.6-standard",
        evidence_ids=["E12", "E19"],
        atomic_scope="Entity DML",
        provenance=ClaimProvenance.VENDOR_CONDITIONAL,
        write_op=w_del,
        query_op=q_after,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=True,
        target_id=1,
        stage1_exact_ids=[2, 3, 4],
        stage1_target_still_violates=False,
        eligible_ids_ref={2, 3, 4},
        ann_topk_q1=[2, 4],  # missed id=3
        top_k=3,
    )
    c3_cases.append(fg_c3_miss.verdict.label)

    # C3.3: Repeated ANN Top-K drift with valid membership -> Gate 5 PASS
    fg_c3_drift = evaluate_five_gates(
        verdict_id="C3-DRIFT",
        config_hash="f" * 64,
        run_id="r1",
        case_id="S3",
        profile_id="milvus-2.6-standard",
        evidence_ids=["E12", "E19"],
        atomic_scope="Entity DML",
        provenance=ClaimProvenance.VENDOR_CONDITIONAL,
        write_op=w_del,
        query_op=q_after,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=True,
        target_id=1,
        stage1_exact_ids=[2, 3],
        stage1_target_still_violates=False,
        eligible_ids_ref={2, 3, 4},
        ann_topk_q1=[2, 3],
        ann_topk_q2=[2, 4],
        top_k=2,
    )
    c3_cases.append(fg_c3_drift.verdict.label)

    # --- C4: Ambiguous Timeouts / WCF Errors -> MUST INDETERMINATE ---
    c4_cases: list[VerdictLabel] = []
    w_indet = _mk_entry(1, 1, OperationType.DELETE, 10, 20, status=OperationStatus.INDETERMINATE)
    fg_c4 = evaluate_five_gates(
        verdict_id="C4-WCF",
        config_hash="f" * 64,
        run_id="r1",
        case_id="S8",
        profile_id="qdrant-1.19-cluster",
        evidence_ids=["E09"],
        atomic_scope="Point Op",
        provenance=ClaimProvenance.VENDOR,
        write_op=w_indet,
        query_op=q_after,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=True,
        target_id=1,
        stage1_exact_ids=[1],
        stage1_target_still_violates=True,
        eligible_ids_ref=set(),
    )
    c4_cases.append(fg_c4.verdict.label)

    t_c4_model = [
        _mk_entry(1, 1, OperationType.INSERT, 10, 20, status=OperationStatus.INDETERMINATE, inputs={"record": rec1_v1.model_dump(), "version": 1}),
        _mk_entry(2, 1, OperationType.GET, 30, 40, outputs={"exists": False}),
    ]
    c4_cases.append(check_trace_model_a(t_c4_model).overall_label)

    return CorpusEvalSummary(
        c1_total=len(c1_cases),
        c1_false_positives=sum(1 for x in c1_cases if x != VerdictLabel.PASS),
        c2_total=len(c2_cases),
        c2_false_negatives=sum(1 for x in c2_cases if x not in {VerdictLabel.VIOLATION_V, VerdictLabel.VIOLATION_R}),
        c3_total=len(c3_cases),
        c3_false_positives=sum(1 for x in c3_cases if x != VerdictLabel.PASS),
        c4_total=len(c4_cases),
        c4_correct_indeterminate=sum(1 for x in c4_cases if x == VerdictLabel.INDETERMINATE),
    )
