"""Pre-Registered Pilot Calibration Runner (Section 8.3 & Appendix C.2 Threshold Worksheet).

Computes empirical rho, DEFF, K_runs, Checker UNKNOWN Ceiling, and ANN Stability Baseline
to freeze Table C.2 parameters into test-manifest.json before running the main campaign.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from vdb_verifier.core.models import OperationStatus, OperationType, TraceEntry, VerdictLabel
from vdb_verifier.oracle.five_gate import jaccard_stability, recall_at_k
from vdb_verifier.oracle.linearizability import check_per_key_linearizability
from vdb_verifier.validation.mutants import run_8_group_mutation_suite
from vdb_verifier.validation.stats_deff import compute_clustered_budget, estimate_icc_rho


@dataclass(slots=True)
class PilotWorksheetC2:
    """Frozen Table C.2 Threshold Worksheet parameters derived from Pilot."""

    alpha: float
    target_p: float
    cluster_size_m: int
    estimated_rho: float
    deff: float
    n_ind: int
    n_clustered: int
    k_runs: int
    mutation_sensitivity: float
    checker_unknown_ceiling_ops: int
    ann_baseline_recall_at_k: float
    ann_baseline_jaccard: float
    replay_budget: int
    runtime_budget_sec: int

    def save_json(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return out


def probe_checker_unknown_ceiling(
    max_ops_candidates: tuple[int, ...] = (8, 12, 16, 20),
    max_time_ms: float = 200.0,
    max_states: int = 20_000,
) -> int:
    """Find largest single-key concurrent history size that stays decisive within budget (RQ4)."""
    best_decisive = 0
    for n_ops in max_ops_candidates:
        entries: list[TraceEntry] = []
        for i in range(1, n_ops + 1):
            entries.append(
                TraceEntry(
                    Experiment_ID="pilot-ceiling",
                    Database_Config_ID="0" * 64,
                    Workload_Seed=1,
                    Client_ID=f"c{i % 4}",
                    Session_ID="s0",
                    Operation_ID=i,
                    Object_ID=1,
                    Operation_Type=OperationType.UPDATE_OBJECT if i % 2 == 1 else OperationType.GET,
                    Invoke_TS=i * 10,
                    Response_TS=i * 10 + 15,
                    Operation_Status=OperationStatus.OK,
                    Inputs={"version": i} if i % 2 == 1 else {},
                    Outputs={"exists": True} if i % 2 == 0 else {},
                    Observed_Version={"tag_obs": max(1, i - 1)} if i % 2 == 0 else {},
                )
            )
        rep = check_per_key_linearizability(entries, max_time_ms=max_time_ms, max_states=max_states)
        if rep.overall_label != VerdictLabel.UNKNOWN:
            best_decisive = n_ops
        else:
            break
    return best_decisive


def run_pilot_calibration(
    pilot_cluster_outcomes: list[list[int]],
    ann_pairs: list[tuple[list[int], list[int], list[int], int]] | None = None,
    alpha: float = 0.05,
    target_p: float = 0.01,
    cluster_size_m: int = 500,
    replay_budget: int = 10,
    runtime_budget_sec: int = 120,
) -> PilotWorksheetC2:
    """Compute and return a frozen PilotWorksheetC2 from empirical Pilot runs.

    ann_pairs: optional list of (exact_topk, ann_topk_q1, ann_topk_q2, eligible_count).
    """
    rho = estimate_icc_rho(pilot_cluster_outcomes)
    budget = compute_clustered_budget(
        alpha=alpha,
        target_p=target_p,
        cluster_size_m=cluster_size_m,
        rho=rho,
    )
    mut_report = run_8_group_mutation_suite()
    ceiling = probe_checker_unknown_ceiling()

    recalls: list[float] = []
    jaccards: list[float] = []
    for exact_ids, q1_ids, q2_ids, elig_cnt in ann_pairs or []:
        k = max(len(exact_ids), len(q1_ids), 1)
        recalls.append(recall_at_k(q1_ids, exact_ids, elig_cnt, k))
        jaccards.append(jaccard_stability(q1_ids, q2_ids))

    return PilotWorksheetC2(
        alpha=alpha,
        target_p=target_p,
        cluster_size_m=cluster_size_m,
        estimated_rho=rho,
        deff=budget.deff,
        n_ind=budget.n_ind,
        n_clustered=budget.n_clustered,
        k_runs=budget.k_runs,
        mutation_sensitivity=mut_report.sensitivity,
        checker_unknown_ceiling_ops=ceiling,
        ann_baseline_recall_at_k=(sum(recalls) / len(recalls)) if recalls else 1.0,
        ann_baseline_jaccard=(sum(jaccards) / len(jaccards)) if jaccards else 1.0,
        replay_budget=replay_budget,
        runtime_budget_sec=runtime_budget_sec,
    )


def freeze_test_manifest(
    output_path: str | Path,
    worksheet: PilotWorksheetC2,
    hnsw_params: dict[str, dict[str, Any]],
    environment_snapshot: dict[str, Any] | None = None,
) -> Path:
    """Write frozen test-manifest.json before launching the main Phase 4 campaign."""
    manifest = {
        "manifest_version": "1.0",
        "pilot_worksheet_c2": asdict(worksheet),
        "hnsw_params_by_sut": hnsw_params,
        "environment": environment_snapshot or {},
    }
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return path
