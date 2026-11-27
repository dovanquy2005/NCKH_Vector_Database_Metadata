"""Per-Key Linearizability Checker (P8) following Soundness-First principle.

- Accepts ONLY single-key operations (INSERT, UPSERT_*, UPDATE_*, DELETE, GET).
- Explicitly rejects multi-key SEARCH_ANN operations (Table 6, P8).
- Enforces strict time & state-space budgets: returns UNKNOWN if exhausted (Section 7.1, Table 13).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from vdb_verifier.core.models import (
    ClaimProvenance,
    OperationStatus,
    OperationType,
    TraceEntry,
    VerdictLabel,
)

ALLOWED_P8_OPS: frozenset[OperationType] = frozenset(
    {
        OperationType.INSERT,
        OperationType.UPSERT_OVERRIDE,
        OperationType.UPSERT_MERGE,
        OperationType.UPDATE_OBJECT,
        OperationType.DELETE,
        OperationType.GET,
    }
)


@dataclass(frozen=True, slots=True)
class KeyOp:
    """Compact single-key operation representation for linearizability search."""

    op_id: int
    op_type: OperationType
    invoke_ts: int
    response_ts: int
    status: OperationStatus
    written_version: int | None  # None for DELETE or GET
    observed_exists: bool | None  # For GET
    observed_version: int | None  # For GET


@dataclass(slots=True)
class PerKeyResult:
    key: int
    label: VerdictLabel
    states_explored: int
    elapsed_ms: float
    linearization_order: list[int] | None = None
    reason: str = ""


@dataclass(slots=True)
class LinearizabilityReport:
    overall_label: VerdictLabel
    total_states_explored: int
    total_elapsed_ms: float
    per_key: dict[int, PerKeyResult] = field(default_factory=dict)
    reason: str = ""


def _to_key_op(entry: TraceEntry) -> KeyOp:
    w_ver = entry.inputs.get("version")
    written_ver = int(w_ver) if w_ver is not None else None

    obs_exists: bool | None = None
    obs_ver: int | None = None
    if entry.operation_type == OperationType.GET:
        obs_exists = bool(entry.outputs.get("exists", entry.outputs.get("record") is not None))
        raw_tag = entry.observed_version.get("tag_obs")
        obs_ver = int(raw_tag) if raw_tag is not None else None

    return KeyOp(
        op_id=entry.operation_id,
        op_type=entry.operation_type,
        invoke_ts=entry.invoke_ts,
        response_ts=entry.response_ts,
        status=entry.operation_status,
        written_version=written_ver,
        observed_exists=obs_exists,
        observed_version=obs_ver,
    )


def _check_single_key(
    key: int,
    ops: list[KeyOp],
    violation_label: VerdictLabel,
    max_time_ms: float,
    max_states: int,
) -> PerKeyResult:
    """Bitmask DFS with memoization over (completed_mask, current_version)."""
    start_ns = time.monotonic_ns()
    n = len(ops)
    if n == 0:
        return PerKeyResult(key=key, label=VerdictLabel.PASS, states_explored=0, elapsed_ms=0.0, linearization_order=[])

    # Sort by invoke_ts for better pruning
    ordered = sorted(ops, key=lambda o: (o.invoke_ts, o.response_ts, o.op_id))
    full_mask = (1 << n) - 1

    # Precompute real-time predecessors: must_precede[i] is bitmask of ops j with response_ts(j) < invoke_ts(i)
    must_precede = [0] * n
    for i in range(n):
        mask = 0
        inv_i = ordered[i].invoke_ts
        for j in range(n):
            if ordered[j].response_ts < inv_i:
                mask |= 1 << j
        must_precede[i] = mask

    visited_failed: set[tuple[int, int | None]] = set()
    states_explored = 0
    budget_exceeded = False
    found_order: list[int] | None = None

    def _dfs(completed_mask: int, cur_version: int | None, path: list[int]) -> bool:
        nonlocal states_explored, budget_exceeded, found_order

        if completed_mask == full_mask:
            found_order = list(path)
            return True

        states_explored += 1
        if states_explored > max_states:
            budget_exceeded = True
            return False
        if (states_explored & 63) == 0 and (time.monotonic_ns() - start_ns) / 1e6 > max_time_ms:
            budget_exceeded = True
            return False

        memo_key = (completed_mask, cur_version)
        if memo_key in visited_failed:
            return False

        # Candidate next ops: not yet completed, and all real-time predecessors are completed
        # Further Wing-Gong pruning: next op's invoke_ts must be <= min(response_ts of all remaining ops)
        min_rem_resp = min(
            ordered[i].response_ts for i in range(n) if not (completed_mask & (1 << i))
        )

        for i in range(n):
            bit = 1 << i
            if completed_mask & bit:
                continue
            if (must_precede[i] & completed_mask) != must_precede[i]:
                continue
            op = ordered[i]
            if op.invoke_ts > min_rem_resp:
                continue

            next_mask = completed_mask | bit

            # ABORTED operations have no state effect
            if op.status == OperationStatus.ABORTED:
                path.append(op.op_id)
                if _dfs(next_mask, cur_version, path):
                    return True
                path.pop()
                if budget_exceeded:
                    return False
                continue

            if op.op_type == OperationType.GET:
                if op.status == OperationStatus.INDETERMINATE:
                    # Indeterminate read imposes no observation constraint
                    path.append(op.op_id)
                    if _dfs(next_mask, cur_version, path):
                        return True
                    path.pop()
                else:
                    exists_ok = (cur_version is not None) == bool(op.observed_exists)
                    ver_ok = (not op.observed_exists) or (op.observed_version is None) or (cur_version == op.observed_version)
                    if exists_ok and ver_ok:
                        path.append(op.op_id)
                        if _dfs(next_mask, cur_version, path):
                            return True
                        path.pop()
                if budget_exceeded:
                    return False
                continue

            # Write operation (INSERT, UPSERT_*, UPDATE_OBJECT, DELETE)
            next_version = None if op.op_type == OperationType.DELETE else op.written_version

            # Branch 1: write took effect
            path.append(op.op_id)
            if _dfs(next_mask, next_version, path):
                return True
            path.pop()
            if budget_exceeded:
                return False

            # Branch 2: if INDETERMINATE write, it may also have NOT taken effect
            if op.status == OperationStatus.INDETERMINATE:
                path.append(op.op_id)
                if _dfs(next_mask, cur_version, path):
                    return True
                path.pop()
                if budget_exceeded:
                    return False

        visited_failed.add(memo_key)
        return False

    ok = _dfs(0, None, [])
    elapsed_ms = (time.monotonic_ns() - start_ns) / 1e6

    if ok:
        return PerKeyResult(
            key=key,
            label=VerdictLabel.PASS,
            states_explored=states_explored,
            elapsed_ms=elapsed_ms,
            linearization_order=found_order,
            reason="Valid per-key linearization found.",
        )
    if budget_exceeded:
        return PerKeyResult(
            key=key,
            label=VerdictLabel.UNKNOWN,
            states_explored=states_explored,
            elapsed_ms=elapsed_ms,
            reason=f"Budget exhausted (states={states_explored}/{max_states}, time={elapsed_ms:.2f}/{max_time_ms}ms).",
        )
    return PerKeyResult(
        key=key,
        label=violation_label,
        states_explored=states_explored,
        elapsed_ms=elapsed_ms,
        reason="No valid sequential linearization preserves real-time order <_rt.",
    )


def check_per_key_linearizability(
    entries: list[TraceEntry],
    provenance: ClaimProvenance = ClaimProvenance.VENDOR_CONDITIONAL,
    max_time_ms: float = 2000.0,
    max_states: int = 100_000,
) -> LinearizabilityReport:
    """Run P8 Per-Key Linearizability Checker across all single-key operations in trace."""
    for entry in entries:
        if entry.operation_type == OperationType.SEARCH_ANN:
            raise ValueError(
                "P8 Per-Key Linearizability forbids multi-key SEARCH_ANN operations (Table 6)."
            )
        if entry.operation_type not in ALLOWED_P8_OPS:
            raise ValueError(
                f"Operation {entry.operation_type} is not a single-key P8 operation."
            )
        if not isinstance(entry.object_id, int):
            raise TypeError(
                f"P8 requires scalar integer Object_ID, got {entry.object_id!r}."
            )

    violation_label = (
        VerdictLabel.VIOLATION_V
        if provenance in {ClaimProvenance.VENDOR, ClaimProvenance.VENDOR_CONDITIONAL}
        else VerdictLabel.VIOLATION_R
    )

    by_key: dict[int, list[KeyOp]] = {}
    for entry in entries:
        assert isinstance(entry.object_id, int)
        by_key.setdefault(entry.object_id, []).append(_to_key_op(entry))

    per_key_results: dict[int, PerKeyResult] = {}
    total_states = 0
    total_ms = 0.0

    for key in sorted(by_key.keys()):
        res = _check_single_key(
            key=key,
            ops=by_key[key],
            violation_label=violation_label,
            max_time_ms=max_time_ms,
            max_states=max_states,
        )
        per_key_results[key] = res
        total_states += res.states_explored
        total_ms += res.elapsed_ms

    labels = {r.label for r in per_key_results.values()}
    if VerdictLabel.VIOLATION_V in labels:
        overall = VerdictLabel.VIOLATION_V
    elif VerdictLabel.VIOLATION_R in labels:
        overall = VerdictLabel.VIOLATION_R
    elif VerdictLabel.UNKNOWN in labels:
        overall = VerdictLabel.UNKNOWN
    else:
        overall = VerdictLabel.PASS

    return LinearizabilityReport(
        overall_label=overall,
        total_states_explored=total_states,
        total_elapsed_ms=total_ms,
        per_key=per_key_results,
    )
