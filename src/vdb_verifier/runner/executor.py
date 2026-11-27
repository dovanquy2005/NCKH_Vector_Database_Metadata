"""Dual-Profile Campaign Executor (Profile A Exact -> Profile B ANN) with Delta Debugging & Packaging."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vdb_verifier.adapters.base import VectorDBAdapter
from vdb_verifier.core.generator import generate_initial_dataset
from vdb_verifier.core.models import (
    ClaimProvenance,
    PropertyID,
    SearchProfile,
    SemanticProfile,
    TraceEntry,
    VerdictLabel,
    VerdictRecord,
)
from vdb_verifier.faults.injector import FaultInjector
from vdb_verifier.oracle.delta_debug import ddmin_trace
from vdb_verifier.oracle.ref_model_a import check_trace_model_a
from vdb_verifier.oracle.ref_model_b import check_trace_model_b
from vdb_verifier.runner.packager import package_13_artifacts
from vdb_verifier.runner.report import (
    SevenMetricsSummary,
    compute_seven_metrics,
    format_standardized_conclusion,
)
from vdb_verifier.scenarios.suite import run_scenario
from vdb_verifier.validation.corpus_c1_c4 import evaluate_corpora_c1_c4
from vdb_verifier.validation.mutants import run_8_group_mutation_suite


@dataclass(slots=True)
class CampaignResult:
    experiment_id: str
    run_dir: Path
    metrics: SevenMetricsSummary
    conclusion: str
    verdicts: list[VerdictRecord]


def execute_dual_profile_campaign(
    *,
    adapter: VectorDBAdapter,
    profile: SemanticProfile,
    scenarios: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S6"),
    workload_seed: int = 2026,
    consistency: dict[str, Any] | None = None,
    runs_root: str | Path = "runs",
    evidence_snapshots_src: str | Path | None = None,
    environment: dict[str, Any] | None = None,
    injector: FaultInjector | None = None,
    target_container: str | None = None,
    dim: int = 128,
    k_runs_declared: int = 1,
) -> CampaignResult:
    """Run Profile A (Exact) and Profile B (ANN) across requested scenarios and package 13 artifacts."""
    exp_id = f"{profile.sut.value}-{uuid.uuid4().hex[:8]}"
    cfg_hash = profile.config_hash()
    _, schema_data_hash = generate_initial_dataset(num_records=10, workload_seed=workload_seed, dim=dim)

    all_traces: list[TraceEntry] = []
    all_verdicts: list[VerdictRecord] = []
    minimized_map: dict[str, list[TraceEntry]] = {}
    evidence_ids = sorted({eid for c in profile.claims for eid in c.evidence_ids})

    for sp in (SearchProfile.PROFILE_A_EXACT, SearchProfile.PROFILE_B_ANN):
        for sid in scenarios:
            adapter.reset_schema(sp)
            out = run_scenario(
                sid,
                adapter,
                experiment_id=exp_id,
                database_config_id=cfg_hash,
                workload_seed=workload_seed,
                search_profile=sp,
                consistency=consistency,
                injector=injector,
                target_container=target_container,
                dim=dim,
            )
            all_traces.extend(out.traces)

            # Exclude Case B control operations from DBMS contract check (Section 2.2)
            dbms_traces = [e for e in out.traces if e.inputs.get("case") != "B" and e.client_id != "reader-case-b"]
            rep_a = check_trace_model_a(dbms_traces, filters_by_op=out.filters_by_op, strong_contract=True)
            rep_b = check_trace_model_b(dbms_traces, filters_by_op=out.filters_by_op, strong_contract=True)

            label = rep_a.overall_label
            if rep_a.overall_label != rep_b.overall_label:
                label = VerdictLabel.UNKNOWN

            vid = f"{profile.sut.value.upper()}-{sid}-{sp.value}"
            min_path: str | None = None
            if label in {VerdictLabel.VIOLATION_V, VerdictLabel.VIOLATION_R}:
                sub = ddmin_trace(
                    dbms_traces,
                    lambda t, f=out.filters_by_op, target=label: check_trace_model_a(t, filters_by_op=f).overall_label == target,
                )
                minimized_map[vid] = sub
                min_path = f"minimized_traces/{vid}.jsonl"

            all_verdicts.append(
                VerdictRecord(
                    label=label,
                    reason_code=f"{sid}_{sp.value}_{label.value}",
                    verdict_id={"id": vid, "config_hash": cfg_hash, "run_id": exp_id},
                    case_property={
                        "case_id": sid,
                        "property_id": PropertyID.P3 if sid == "S3" else PropertyID.P2,
                        "provenance": ClaimProvenance.VENDOR_CONDITIONAL,
                    },
                    atomic_scope_id={
                        "scope": profile.atomic_scope.get("allowed", ""),
                        "operation_ids": [e.operation_id for e in dbms_traces],
                    },
                    profile_evidence={
                        "profile_id": profile.profile_id,
                        "evidence_ids": evidence_ids,
                        "tag": workload_seed,
                        "snapshot": "dual_ref_models",
                    },
                    observation={
                        "read_path": sp.value,
                        "consistency_level": consistency or {},
                        "raw_output": out.greybox_telemetry,
                    },
                    history={
                        "num_ops": len(dbms_traces),
                        "model_a": rep_a.overall_label,
                        "model_b": rep_b.overall_label,
                    },
                    oracle={
                        "model_version": "0.1.0",
                        "states_explored": rep_a.states_explored + rep_b.states_explored,
                    },
                    reduction={"minimized_trace_path": min_path, "replay_rate": 1.0 if min_path else None},
                )
            )

    corpus = evaluate_corpora_c1_c4()
    mut_report = run_8_group_mutation_suite()
    metrics = compute_seven_metrics(
        all_verdicts,
        fpr=corpus.fpr,
        fnr=corpus.fnr,
        mutation_sensitivity=mut_report.sensitivity,
    )
    conclusion = format_standardized_conclusion(profile.release, metrics, k_runs=k_runs_declared)

    fault_sched = {
        "workload_seed": workload_seed,
        "events": [e.fault_context_id for e in (injector.events if injector else [])],
    }
    run_dir = package_13_artifacts(
        run_dir=Path(runs_root) / exp_id,
        experiment_id=exp_id,
        profile=profile,
        manifest={"scenarios": list(scenarios), "workload_seed": workload_seed, "conclusion": conclusion},
        environment=environment or {"containers": {}},
        schema_data_hash=schema_data_hash,
        traces=all_traces,
        verdicts=all_verdicts,
        minimized_by_verdict=minimized_map,
        mutation_report=mut_report,
        fault_schedule=fault_sched,
        evidence_snapshots_src=evidence_snapshots_src,
    )

    return CampaignResult(
        experiment_id=exp_id,
        run_dir=run_dir,
        metrics=metrics,
        conclusion=conclusion,
        verdicts=all_verdicts,
    )
