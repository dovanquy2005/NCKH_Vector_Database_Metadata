"""8-Group Mutation Testing Harness for Verifier Sensitivity Validation (RQ3).

Aligned with Section 8.1 Layer 3:
(1) Semantic, (2) State, (3) Atomicity, (4) Filter,
(5) Visibility, (6) Concurrency, (7) Recovery, (8) Observation.
Equivalent/N/A mutants are frozen and excluded from Killed/Applicable denominator.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

from vdb_verifier.core.generator import (
    REFERENCE_EPSILON_L2,
    QuantizationMode,
    generate_record,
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
from vdb_verifier.filters.ast import Eq
from vdb_verifier.oracle.five_gate import evaluate_five_gates
from vdb_verifier.oracle.linearizability import check_per_key_linearizability
from vdb_verifier.oracle.ref_model_a import check_trace_model_a


class MutantGroup(StrEnum):
    SEMANTIC = "1_Semantic"
    STATE = "2_State"
    ATOMICITY = "3_Atomicity"
    FILTER = "4_Filter"
    VISIBILITY = "5_Visibility"
    CONCURRENCY = "6_Concurrency"
    RECOVERY = "7_Recovery"
    OBSERVATION = "8_Observation"


@dataclass(slots=True)
class MutantOutcome:
    mutant_id: str
    group: MutantGroup
    description: str
    applicable: bool
    killed: bool
    observed_label: VerdictLabel
    exclusion_reason: str | None = None


@dataclass(slots=True)
class MutationReport:
    total_mutants: int
    applicable_mutants: int
    killed_mutants: int
    equivalent_or_na: int
    sensitivity: float
    per_group: dict[str, dict[str, int | float]]
    outcomes: list[MutantOutcome]

    def save_json(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return p


def _te(
    op_id: int,
    oid: int | list[int],
    op_type: OperationType,
    inv: int,
    resp: int,
    inputs: dict | None = None,
    outputs: dict | None = None,
    obs: dict | None = None,
) -> TraceEntry:
    return TraceEntry(
        Experiment_ID="mutant-suite",
        Database_Config_ID="1" * 64,
        Workload_Seed=101,
        Client_ID="c0",
        Session_ID="s0",
        Operation_ID=op_id,
        Object_ID=oid,
        Operation_Type=op_type,
        Invoke_TS=inv,
        Response_TS=resp,
        Operation_Status=OperationStatus.OK,
        Inputs=inputs or {},
        Outputs=outputs or {},
        Observed_Version=obs or {},
    )


def run_8_group_mutation_suite() -> MutationReport:
    """Execute representative fault mutants across all 8 groups and compute Killed/Applicable."""
    rec1 = generate_record(1, version=1, workload_seed=101, dim=16, allow_nulls=False)
    rec1.metadata.is_active = True
    rec2 = generate_record(1, version=2, workload_seed=101, dim=16, allow_nulls=False)
    rec2.metadata.is_active = False

    outcomes: list[MutantOutcome] = []

    # 1. Semantic: exploratory [R] stale read must NOT be mislabeled as VIOLATION-V
    w_del = _te(1, 1, OperationType.DELETE, 10, 20)
    q_sel = _te(2, [1], OperationType.SEARCH_EXACT, 30, 40, outputs={"ids": [1]})
    fg_sem = evaluate_five_gates(
        verdict_id="M-SEM-1",
        config_hash="1" * 64,
        run_id="m",
        case_id="S11",
        profile_id="milvus-2.6-standard",
        evidence_ids=["E12"],
        atomic_scope="Entity DML",
        provenance=ClaimProvenance.RESEARCH,
        write_op=w_del,
        query_op=q_sel,
        capabilities=ObservationCapabilities(),
        contract_requires_visibility=False,
        target_id=1,
        stage1_exact_ids=[1],
        stage1_target_still_violates=True,
        eligible_ids_ref=set(),
    )
    outcomes.append(
        MutantOutcome(
            "M-SEM-01",
            MutantGroup.SEMANTIC,
            "Exploratory [R] stale read classified as VIOLATION-R (not VIOLATION-V)",
            applicable=True,
            killed=(fg_sem.verdict.label == VerdictLabel.VIOLATION_R),
            observed_label=fg_sem.verdict.label,
        )
    )

    # 2. State: phantom/unwritten version tag (P6)
    rep_state = check_trace_model_a(
        [
            _te(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec1.model_dump(), "version": 1}),
            _te(2, 1, OperationType.GET, 30, 40, outputs={"exists": True}, obs={"v_ver": 99, "m_ver": 99, "tag_obs": 99}),
        ]
    )
    outcomes.append(
        MutantOutcome(
            "M-STATE-01",
            MutantGroup.STATE,
            "Phantom unwritten version tag tau=99 detected (P6)",
            applicable=True,
            killed=(rep_state.overall_label == VerdictLabel.VIOLATION_V),
            observed_label=rep_state.overall_label,
        )
    )

    # 3. Atomicity: torn vector-metadata state (P2)
    rep_atom = check_trace_model_a(
        [
            _te(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec1.model_dump(), "version": 1}),
            _te(2, 1, OperationType.UPDATE_OBJECT, 30, 40, inputs={"record": rec2.model_dump(), "version": 2}),
            _te(3, 1, OperationType.GET, 50, 60, outputs={"exists": True}, obs={"v_ver": 2, "m_ver": 1, "tag_obs": 2}),
        ]
    )
    outcomes.append(
        MutantOutcome(
            "M-ATOM-01",
            MutantGroup.ATOMICITY,
            "Torn object (v_ver=2, m_ver=1) detected on Case A update (P2)",
            applicable=True,
            killed=(rep_atom.overall_label == VerdictLabel.VIOLATION_V),
            observed_label=rep_atom.overall_label,
        )
    )

    # 4. Filter: filter bypass on ANN (P3)
    rep_filt = check_trace_model_a(
        [
            _te(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec2.model_dump(), "version": 2}),
            _te(2, [1], OperationType.SEARCH_ANN, 30, 40, outputs={"ids": [1]}),
        ],
        filters_by_op={2: Eq("is_active", True)},
    )
    outcomes.append(
        MutantOutcome(
            "M-FILT-01",
            MutantGroup.FILTER,
            "Filter bypass returning is_active=False under is_active==True (P3)",
            applicable=True,
            killed=(rep_filt.overall_label == VerdictLabel.VIOLATION_V),
            observed_label=rep_filt.overall_label,
        )
    )

    # 5. Visibility: deleted object still returned after strong contract (P5)
    rep_vis = check_trace_model_a(
        [
            _te(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec1.model_dump(), "version": 1}),
            _te(2, 1, OperationType.DELETE, 30, 40),
            _te(3, 1, OperationType.GET, 50, 60, outputs={"exists": True}, obs={"tag_obs": 1}),
        ]
    )
    outcomes.append(
        MutantOutcome(
            "M-VIS-01",
            MutantGroup.VISIBILITY,
            "Stale delete still visible via GET after DELETE OK (P5)",
            applicable=True,
            killed=(rep_vis.overall_label == VerdictLabel.VIOLATION_V),
            observed_label=rep_vis.overall_label,
        )
    )

    # 6. Concurrency: non-linearizable stale read after later write completes (P8)
    rep_conc = check_per_key_linearizability(
        [
            _te(1, 1, OperationType.INSERT, 10, 20, inputs={"version": 1}),
            _te(2, 1, OperationType.UPDATE_OBJECT, 30, 40, inputs={"version": 2}),
            _te(3, 1, OperationType.GET, 50, 60, outputs={"exists": True}, obs={"tag_obs": 1}),
        ]
    )
    outcomes.append(
        MutantOutcome(
            "M-CONC-01",
            MutantGroup.CONCURRENCY,
            "Non-linearizable read returning v1 after v2 completed (P8)",
            applicable=True,
            killed=(rep_conc.overall_label == VerdictLabel.VIOLATION_V),
            observed_label=rep_conc.overall_label,
        )
    )

    # 7. Recovery: committed record lost after simulated crash R2 (P1)
    rep_rec = check_trace_model_a(
        [
            _te(1, 1, OperationType.INSERT, 10, 20, inputs={"record": rec1.model_dump(), "version": 1}),
            _te(2, 1, OperationType.GET, 50, 60, outputs={"exists": False}),
        ]
    )
    outcomes.append(
        MutantOutcome(
            "M-REC-01",
            MutantGroup.RECOVERY,
            "Committed record lost after R2 crash boundary (P1)",
            applicable=True,
            killed=(rep_rec.overall_label == VerdictLabel.VIOLATION_V),
            observed_label=rep_rec.overall_label,
        )
    )

    # 8. Observation: delta <= 2*epsilon or missing channel -> MUST return NOT-OBSERVABLE
    eps = REFERENCE_EPSILON_L2[QuantizationMode.SQ8]
    v_same = infer_vector_version(rec1.vector, {1: rec1.vector, 2: rec1.vector}, epsilon=eps)
    fg_obs = evaluate_five_gates(
        verdict_id="M-OBS-1",
        config_hash="1" * 64,
        run_id="m",
        case_id="S4",
        profile_id="pgvector-18-0.8.6-primary",
        evidence_ids=["E01"],
        atomic_scope="SQL Row",
        provenance=ClaimProvenance.VENDOR,
        write_op=w_del,
        query_op=q_sel,
        capabilities=ObservationCapabilities(EXISTS=False, SEARCH=True, TIME=True),
        contract_requires_visibility=True,
        target_id=1,
        stage1_exact_ids=[],
        stage1_target_still_violates=False,
        eligible_ids_ref=set(),
    )
    outcomes.append(
        MutantOutcome(
            "M-OBS-01",
            MutantGroup.OBSERVATION,
            "Missing observation primitive & delta<=2*eps yield NOT-OBSERVABLE",
            applicable=True,
            killed=(v_same is None and fg_obs.verdict.label == VerdictLabel.NOT_OBSERVABLE),
            observed_label=fg_obs.verdict.label,
        )
    )

    # Frozen equivalent / N/A mutant example (excluded from denominator per Section 8.1)
    outcomes.append(
        MutantOutcome(
            "M-FILT-EQ-NA",
            MutantGroup.FILTER,
            "P4 completeness check on ANN Profile B (frozen N/A per Table 9)",
            applicable=False,
            killed=False,
            observed_label=VerdictLabel.NOT_OBSERVABLE,
            exclusion_reason="P4 is N/A on ANN mode; excluded from Killed/Applicable denominator.",
        )
    )

    applicable = [o for o in outcomes if o.applicable]
    killed = [o for o in applicable if o.killed]
    per_group: dict[str, dict[str, int | float]] = {}
    for g in MutantGroup:
        g_app = [o for o in applicable if o.group == g]
        g_kill = [o for o in g_app if o.killed]
        per_group[g.value] = {
            "applicable": len(g_app),
            "killed": len(g_kill),
            "sensitivity": 1.0 if not g_app else len(g_kill) / len(g_app),
        }

    return MutationReport(
        total_mutants=len(outcomes),
        applicable_mutants=len(applicable),
        killed_mutants=len(killed),
        equivalent_or_na=len(outcomes) - len(applicable),
        sensitivity=0.0 if not applicable else len(killed) / len(applicable),
        per_group=per_group,
        outcomes=outcomes,
    )
