"""Novelty Positioning Benchmark Suite (Section 8.2, Table 15, Gate 6).

Demonstrates hybrid failure/tolerance cases (vector quantization delta>2*eps + metadata filter
+ GuaranteeTs/async wait + ANN Top-K drift) where Jepsen/Porcupine, Elle, and ANN Benchmarks
either produce false positives or miss consistency violations.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from vdb_verifier.core.generator import (
    REFERENCE_EPSILON_L2,
    QuantizationMode,
    generate_vector,
    infer_vector_version,
)
from vdb_verifier.core.models import (
    ClaimProvenance,
    ObservationCapabilities,
    OperationStatus,
    OperationType,
    TraceEntry,
    VerdictLabel,
)
from vdb_verifier.oracle.five_gate import evaluate_five_gates


@dataclass(frozen=True, slots=True)
class NoveltyComparisonCase:
    case_id: str
    title: str
    baseline_tool: str
    baseline_failure_mode: str
    our_verdict: VerdictLabel
    our_advantage_verified: bool


def run_novelty_positioning_cases() -> list[NoveltyComparisonCase]:
    """Execute the 3 comparative cases substantiating Section 8.2 Table 15."""
    results: list[NoveltyComparisonCase] = []

    # N1: Quantized vector noise within epsilon (vs Jepsen/Knossos/Porcupine exact equality)
    eps = REFERENCE_EPSILON_L2[QuantizationMode.SQ8]
    v0 = generate_vector(1, version=0, workload_seed=55, epsilon=eps)
    v1 = generate_vector(1, version=1, workload_seed=55, epsilon=eps)
    rng = np.random.default_rng(12)
    noise = rng.standard_normal(128)
    noise = noise / np.linalg.norm(noise) * (0.4 * eps)
    v1_quantized = v1 + noise

    naive_exact_equal = bool(np.array_equal(v1_quantized, v1))
    inferred = infer_vector_version(v1_quantized, {0: v0, 1: v1}, epsilon=eps)
    results.append(
        NoveltyComparisonCase(
            case_id="N1-QUANT-EPS",
            title="SQ8 quantization drift within epsilon on valid update",
            baseline_tool="Jepsen / Knossos / Porcupine",
            baseline_failure_mode="False positive due to strict bit-exact equality failure",
            our_verdict=VerdictLabel.PASS if inferred == 1 else VerdictLabel.VIOLATION_V,
            our_advantage_verified=(not naive_exact_equal and inferred == 1),
        )
    )

    # N2: Hybrid ANN Filter Bypass after strong Delete/Update (vs ANN Benchmarks & Elle)
    w_op = TraceEntry(
        Experiment_ID="novelty", Database_Config_ID="0" * 64, Workload_Seed=55,
        Client_ID="c0", Session_ID="s0", Operation_ID=1, Object_ID=1,
        Operation_Type=OperationType.DELETE, Invoke_TS=10, Response_TS=20,
        Operation_Status=OperationStatus.OK,
    )
    q_op = TraceEntry(
        Experiment_ID="novelty", Database_Config_ID="0" * 64, Workload_Seed=55,
        Client_ID="c0", Session_ID="s0", Operation_ID=2, Object_ID=[1, 2, 3],
        Operation_Type=OperationType.SEARCH_ANN, Invoke_TS=30, Response_TS=40,
        Operation_Status=OperationStatus.OK, Outputs={"ids": [2, 1]},
    )
    fg_bypass = evaluate_five_gates(
        verdict_id="N2-HYBRID", config_hash="0" * 64, run_id="n",
        case_id="S4", profile_id="milvus-2.6-standard", evidence_ids=["E12", "E13"],
        atomic_scope="Entity DML + GuaranteeTs", provenance=ClaimProvenance.VENDOR_CONDITIONAL,
        write_op=w_op, query_op=q_op, capabilities=ObservationCapabilities(),
        contract_requires_visibility=True, target_id=1,
        stage1_exact_ids=[2, 3], stage1_target_still_violates=False,
        eligible_ids_ref={2, 3}, ann_topk_q1=[2, 1], top_k=2,
    )
    results.append(
        NoveltyComparisonCase(
            case_id="N2-HYBRID-BYPASS",
            title="ANN index leaks deleted/filtered entity despite clean Stage-1 store",
            baseline_tool="ANN Benchmarks / Elle",
            baseline_failure_mode="ANN Benchmarks ignores transactional filter soundness; Elle lacks hybrid metric+GuaranteeTs model",
            our_verdict=fg_bypass.verdict.label,
            our_advantage_verified=(fg_bypass.gate_stopped == 4 and fg_bypass.verdict.label == VerdictLabel.VIOLATION_V),
        )
    )

    # N3: Repeated ANN Top-K drift with 100% valid membership (vs naive TopK(Q1)==TopK(Q2))
    fg_drift = evaluate_five_gates(
        verdict_id="N3-DRIFT", config_hash="0" * 64, run_id="n",
        case_id="S3", profile_id="qdrant-1.19-cluster", evidence_ids=["E18", "E22"],
        atomic_scope="Point Op", provenance=ClaimProvenance.VENDOR_CONDITIONAL,
        write_op=w_op, query_op=q_op, capabilities=ObservationCapabilities(),
        contract_requires_visibility=True, target_id=1,
        stage1_exact_ids=[2, 3], stage1_target_still_violates=False,
        eligible_ids_ref={2, 3, 4}, ann_topk_q1=[2, 3], ann_topk_q2=[2, 4], top_k=2,
    )
    results.append(
        NoveltyComparisonCase(
            case_id="N3-TOPK-DRIFT",
            title="Repeated ANN Top-K drift under compaction with valid filter membership",
            baseline_tool="Naive Monotonic Top-K Equality",
            baseline_failure_mode="False positive when TopK(Q1) != TopK(Q2)",
            our_verdict=fg_drift.verdict.label,
            our_advantage_verified=(
                fg_drift.gate_stopped == 5
                and fg_drift.verdict.label == VerdictLabel.PASS
                and fg_drift.jaccard_q1_q2 is not None
                and 0.0 < fg_drift.jaccard_q1_q2 < 1.0
            ),
        )
    )

    return results
