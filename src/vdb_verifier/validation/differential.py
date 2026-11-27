"""Differential cross-checking between independent Reference Model A and Model B.

Aligned with Section 8.1 Layer 1: zero disagreements allowed before freezing oracle code.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from vdb_verifier.core.generator import generate_record
from vdb_verifier.core.models import (
    OperationStatus,
    OperationType,
    TraceEntry,
)
from vdb_verifier.filters.ast import Eq, FilterExpr, eval_filter
from vdb_verifier.oracle.ref_model_a import check_trace_model_a
from vdb_verifier.oracle.ref_model_b import check_trace_model_b


@dataclass(slots=True)
class DifferentialResult:
    traces_tested: int
    agreements: int
    disagreements: list[dict[str, object]] = field(default_factory=list)

    @property
    def agreement_rate(self) -> float:
        return 1.0 if self.traces_tested == 0 else self.agreements / self.traces_tested


def _make_random_trace(
    seed: int,
    num_keys: int = 3,
    num_ops: int = 10,
    inject_bug: bool = False,
) -> tuple[list[TraceEntry], dict[int, FilterExpr]]:
    """Generate a deterministic small-state trace (valid or fault-injected) for differential checks."""
    rng = np.random.default_rng(seed)
    truth: dict[int, tuple[int, dict[str, object]]] = {}
    ver_counter = {k: 0 for k in range(num_keys)}
    entries: list[TraceEntry] = []
    filters: dict[int, FilterExpr] = {}
    ts = 100

    for op_id in range(1, num_ops + 1):
        key = int(rng.integers(0, num_keys))
        choice = int(rng.integers(0, 5))
        invoke_ts = ts
        response_ts = ts + 10
        ts += 20

        if choice in {0, 1}:  # UPSERT_OVERRIDE
            ver_counter[key] += 1
            ver = ver_counter[key]
            rec = generate_record(obj_id=key, version=ver, workload_seed=seed, dim=16, allow_nulls=False)
            status = OperationStatus.ABORTED if int(rng.integers(0, 10)) == 0 else OperationStatus.OK
            if status == OperationStatus.OK:
                truth[key] = (ver, rec.metadata.to_filter_dict())
            entries.append(
                TraceEntry(
                    Experiment_ID=f"diff-{seed}",
                    Database_Config_ID="0" * 64,
                    Workload_Seed=seed,
                    Client_ID="c0",
                    Session_ID="s0",
                    Operation_ID=op_id,
                    Object_ID=key,
                    Operation_Type=OperationType.UPSERT_OVERRIDE,
                    Invoke_TS=invoke_ts,
                    Response_TS=response_ts,
                    Operation_Status=status,
                    Inputs={"record": rec.model_dump(), "version": ver},
                )
            )
        elif choice == 2:  # DELETE
            truth.pop(key, None)
            entries.append(
                TraceEntry(
                    Experiment_ID=f"diff-{seed}",
                    Database_Config_ID="0" * 64,
                    Workload_Seed=seed,
                    Client_ID="c0",
                    Session_ID="s0",
                    Operation_ID=op_id,
                    Object_ID=key,
                    Operation_Type=OperationType.DELETE,
                    Invoke_TS=invoke_ts,
                    Response_TS=response_ts,
                    Operation_Status=OperationStatus.OK,
                )
            )
        elif choice == 3:  # GET
            exists = key in truth
            obs_ver: dict[str, object] = {}
            if exists:
                v = truth[key][0]
                if inject_bug and op_id == num_ops:
                    obs_ver = {"v_ver": v, "m_ver": v - 1, "tag_obs": v}  # Torn object
                else:
                    obs_ver = {"v_ver": v, "m_ver": v, "tag_obs": v}
            elif inject_bug and op_id == num_ops:
                exists = True  # Stale delete
            entries.append(
                TraceEntry(
                    Experiment_ID=f"diff-{seed}",
                    Database_Config_ID="0" * 64,
                    Workload_Seed=seed,
                    Client_ID="c0",
                    Session_ID="s0",
                    Operation_ID=op_id,
                    Object_ID=key,
                    Operation_Type=OperationType.GET,
                    Invoke_TS=invoke_ts,
                    Response_TS=response_ts,
                    Operation_Status=OperationStatus.OK,
                    Outputs={"exists": exists},
                    Observed_Version=obs_ver,
                )
            )
        else:  # QUERY_EXACT with Canonical Filter
            f_expr = Eq("is_active", True)
            filters[op_id] = f_expr
            matched = sorted(
                k for k, (_, meta) in truth.items() if eval_filter(f_expr, meta)
            )
            if inject_bug and op_id == num_ops:
                # Inject filter bypass with non-existent / non-matching key
                matched = sorted(set(matched) | {999})
            entries.append(
                TraceEntry(
                    Experiment_ID=f"diff-{seed}",
                    Database_Config_ID="0" * 64,
                    Workload_Seed=seed,
                    Client_ID="c0",
                    Session_ID="s0",
                    Operation_ID=op_id,
                    Object_ID=list(range(num_keys)),
                    Operation_Type=OperationType.QUERY_EXACT,
                    Invoke_TS=invoke_ts,
                    Response_TS=response_ts,
                    Operation_Status=OperationStatus.OK,
                    Outputs={"ids": matched},
                )
            )

    return entries, filters


def run_differential_check(num_traces: int = 50, base_seed: int = 1000) -> DifferentialResult:
    """Compare Reference Model A vs. Reference Model B across valid and faulty traces."""
    agreements = 0
    disagreements: list[dict[str, object]] = []

    for i in range(num_traces):
        inject_bug = (i % 2 == 1)
        entries, filters = _make_random_trace(seed=base_seed + i, inject_bug=inject_bug)
        rep_a = check_trace_model_a(entries, filters_by_op=filters, strong_contract=True)
        rep_b = check_trace_model_b(entries, filters_by_op=filters, strong_contract=True)

        if rep_a.overall_label == rep_b.overall_label:
            agreements += 1
        else:
            disagreements.append(
                {
                    "seed": base_seed + i,
                    "inject_bug": inject_bug,
                    "model_a": rep_a.overall_label,
                    "model_b": rep_b.overall_label,
                }
            )

    return DifferentialResult(
        traces_tested=num_traces,
        agreements=agreements,
        disagreements=disagreements,
    )
