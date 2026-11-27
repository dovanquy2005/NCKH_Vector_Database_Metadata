"""Two-Stage Verification Protocol & 5-Gate Decision Tree.

Separates filter soundness (P3/P5) from legitimate stale reads, ANN recall misses (Recall@K),
and repeated-query Top-K drift (Jaccard Stability).
Aligned with Section 3.1 (Table 7), Section 3.2 (Eq. 3), and Section 9.2 (Eq. 6).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from vdb_verifier.core.clock import happens_before
from vdb_verifier.core.models import (
    ClaimProvenance,
    ObservationCapabilities,
    OperationStatus,
    PropertyID,
    TraceEntry,
    VerdictLabel,
    VerdictRecord,
)


def jaccard_stability(topk_q1: list[int], topk_q2: list[int]) -> float:
    """Compute Search-Result Stability J(Q1, Q2) per Eq. (3)."""
    s1, s2 = set(topk_q1), set(topk_q2)
    union = s1 | s2
    if not union:
        return 1.0
    return len(s1 & s2) / len(union)


def recall_at_k(
    ann_topk: list[int],
    exact_topk: list[int],
    eligible_count: int,
    k: int,
) -> float:
    """Compute Recall@K = |ANN_TopK ∩ Exact_TopK| / min(K, |Eligible|) per Eq. (6)."""
    denom = min(k, eligible_count)
    if denom <= 0:
        return 1.0
    return len(set(ann_topk) & set(exact_topk)) / denom


@dataclass(slots=True)
class FiveGateOutput:
    """Detailed output of the 5-Gate Two-Stage Oracle."""

    verdict: VerdictRecord
    gate_stopped: int
    ann_recall_miss: bool = False
    recall_k: float | None = None
    jaccard_q1_q2: float | None = None


def evaluate_five_gates(
    *,
    verdict_id: str,
    config_hash: str,
    run_id: str,
    case_id: str,
    profile_id: str,
    evidence_ids: list[str],
    atomic_scope: str,
    provenance: ClaimProvenance,
    write_op: TraceEntry,
    query_op: TraceEntry,
    capabilities: ObservationCapabilities,
    contract_requires_visibility: bool,
    target_id: int,
    stage1_exact_ids: list[int],
    stage1_target_still_violates: bool,
    eligible_ids_ref: set[int],
    ann_topk_q1: list[int] | None = None,
    ann_topk_q2: list[int] | None = None,
    top_k: int = 10,
) -> FiveGateOutput:
    """Execute the 5-Gate Decision Tree (Table 7) and emit an 8-field VerdictRecord."""

    def _build_verdict(
        label: VerdictLabel,
        prop: PropertyID,
        reason_code: str,
        extra_obs: dict[str, Any] | None = None,
    ) -> VerdictRecord:
        return VerdictRecord(
            label=label,
            reason_code=reason_code,
            verdict_id={"id": verdict_id, "config_hash": config_hash, "run_id": run_id},
            case_property={"case_id": case_id, "property_id": prop, "provenance": provenance},
            atomic_scope_id={
                "scope": atomic_scope,
                "operation_ids": [write_op.operation_id, query_op.operation_id],
            },
            profile_evidence={
                "profile_id": profile_id,
                "evidence_ids": evidence_ids,
                "tag": write_op.inputs.get("version"),
                "snapshot": "ref_model",
            },
            observation={
                "read_path": query_op.operation_type,
                "consistency_level": query_op.consistency_level,
                "raw_output": extra_obs or query_op.outputs,
            },
            history={
                "write_ts": [write_op.invoke_ts, write_op.response_ts],
                "query_ts": [query_op.invoke_ts, query_op.response_ts],
                "write_status": write_op.operation_status,
                "query_status": query_op.operation_status,
            },
            oracle={"model_version": "0.1.0", "checker": "FiveGateOracle"},
            reduction={"minimized_trace_path": None, "replay_rate": None},
        )

    # Pre-check minimum observation primitives (Table 4)
    if not (capabilities.exists and capabilities.search and capabilities.time):
        return FiveGateOutput(
            verdict=_build_verdict(
                VerdictLabel.NOT_OBSERVABLE,
                PropertyID.P5,
                "MISSING_OBSERVATION_PRIMITIVE",
            ),
            gate_stopped=0,
        )

    # --- Gate 1: Write Status ---
    if write_op.operation_status == OperationStatus.INDETERMINATE:
        return FiveGateOutput(
            verdict=_build_verdict(
                VerdictLabel.INDETERMINATE,
                PropertyID.P5,
                "GATE1_INDETERMINATE_WRITE",
            ),
            gate_stopped=1,
        )

    # --- Gate 2: Real-Time Order & Semantic Contract ---
    precedes = happens_before(write_op.response_ts, query_op.invoke_ts)
    vendor_bound = provenance in {ClaimProvenance.VENDOR, ClaimProvenance.VENDOR_CONDITIONAL}
    if not (precedes and contract_requires_visibility and vendor_bound):
        if provenance == ClaimProvenance.RESEARCH and precedes and stage1_target_still_violates:
            return FiveGateOutput(
                verdict=_build_verdict(
                    VerdictLabel.VIOLATION_R,
                    PropertyID.P5,
                    "GATE2_EXPLORATORY_STALE_READ",
                ),
                gate_stopped=2,
            )
        return FiveGateOutput(
            verdict=_build_verdict(
                VerdictLabel.PASS,
                PropertyID.P5,
                "GATE2_PERMISSIBLE_STALE_READ",
            ),
            gate_stopped=2,
        )

    # --- Gate 3 (Stage 1 — Profile A Exact / GET) ---
    if stage1_target_still_violates or (target_id in stage1_exact_ids and target_id not in eligible_ids_ref):
        return FiveGateOutput(
            verdict=_build_verdict(
                VerdictLabel.VIOLATION_V,
                PropertyID.P5,
                "GATE3_STAGE1_EXACT_VIOLATION",
                extra_obs={"stage1_exact_ids": stage1_exact_ids, "target_id": target_id},
            ),
            gate_stopped=3,
        )

    # If no ANN Stage 2 data supplied, Stage 1 passed completely
    if ann_topk_q1 is None:
        return FiveGateOutput(
            verdict=_build_verdict(VerdictLabel.PASS, PropertyID.P5, "GATE3_STAGE1_PASS"),
            gate_stopped=3,
        )

    # --- Gate 4 (Stage 2 — Profile B ANN Soundness vs Recall@K) ---
    bad_ann_ids = [oid for oid in ann_topk_q1 if oid not in eligible_ids_ref]
    if bad_ann_ids:
        return FiveGateOutput(
            verdict=_build_verdict(
                VerdictLabel.VIOLATION_V,
                PropertyID.P3,
                "GATE4_ANN_FILTER_BYPASS",
                extra_obs={"bad_ann_ids": bad_ann_ids, "ann_topk_q1": ann_topk_q1},
            ),
            gate_stopped=4,
        )

    rec_k = recall_at_k(ann_topk_q1, stage1_exact_ids, len(eligible_ids_ref), top_k)
    missing_from_ann = set(stage1_exact_ids) - set(ann_topk_q1)
    if missing_from_ann:
        return FiveGateOutput(
            verdict=_build_verdict(
                VerdictLabel.PASS,
                PropertyID.P3,
                "GATE4_ANN_RECALL_MISS_NOT_CONSISTENCY_BUG",
                extra_obs={"recall_at_k": rec_k, "missed_ids": sorted(missing_from_ann)},
            ),
            gate_stopped=4,
            ann_recall_miss=True,
            recall_k=rec_k,
        )

    # --- Gate 5 (Stage 2 — Repeated ANN Stability via Jaccard) ---
    if ann_topk_q2 is not None:
        bad_q2 = [oid for oid in ann_topk_q2 if oid not in eligible_ids_ref]
        if bad_q2:
            return FiveGateOutput(
                verdict=_build_verdict(
                    VerdictLabel.VIOLATION_V,
                    PropertyID.P3,
                    "GATE5_ANN_Q2_FILTER_BYPASS",
                    extra_obs={"bad_q2_ids": bad_q2},
                ),
                gate_stopped=5,
                recall_k=rec_k,
            )
        j_score = jaccard_stability(ann_topk_q1, ann_topk_q2)
        reason = "GATE5_ANN_STABILITY_DRIFT_PASS" if ann_topk_q1 != ann_topk_q2 else "GATE5_FULL_PASS"
        return FiveGateOutput(
            verdict=_build_verdict(
                VerdictLabel.PASS,
                PropertyID.P3,
                reason,
                extra_obs={"jaccard": j_score, "recall_at_k": rec_k},
            ),
            gate_stopped=5,
            recall_k=rec_k,
            jaccard_q1_q2=j_score,
        )

    return FiveGateOutput(
        verdict=_build_verdict(
            VerdictLabel.PASS,
            PropertyID.P3,
            "GATE5_FULL_PASS",
            extra_obs={"recall_at_k": rec_k},
        ),
        gate_stopped=5,
        recall_k=rec_k,
        jaccard_q1_q2=1.0,
    )
