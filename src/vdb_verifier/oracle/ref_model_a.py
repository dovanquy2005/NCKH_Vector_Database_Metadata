"""Independent Reference Model A: Explicit Branching State-Machine / Snapshot Model.

Maintains S_possible = {S_old, S_new} on INDETERMINATE writes (Section 2.1, Section 7.1, Section 8.1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from vdb_verifier.core.models import (
    AbstractRecord,
    MetadataRecord,
    OperationStatus,
    OperationType,
    PropertyID,
    TraceEntry,
    VerdictLabel,
)
from vdb_verifier.filters.ast import FilterExpr, eval_filter

Snapshot = dict[int, AbstractRecord]


@dataclass(slots=True)
class PropertyCheckFinding:
    """Single property check outcome produced by a reference model."""

    operation_id: int
    property_id: PropertyID
    label: VerdictLabel
    reason: str


@dataclass(slots=True)
class ModelCheckReport:
    """Aggregate report from running a reference model over a trace."""

    model_name: str
    overall_label: VerdictLabel
    findings: list[PropertyCheckFinding] = field(default_factory=list)
    states_explored: int = 0


def cosine_distance(a: list[float] | np.ndarray, b: list[float] | np.ndarray) -> float:
    va = np.asarray(a, dtype=np.float64)
    vb = np.asarray(b, dtype=np.float64)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na == 0.0 or nb == 0.0:
        return 1.0
    return float(1.0 - float(np.dot(va, vb)) / (na * nb))


def eligible_set(snapshot: Snapshot, filter_expr: FilterExpr | None) -> set[int]:
    """Compute E(S, F) = {x in I | S(x) != bot and F(S(x).m) = True}."""
    if filter_expr is None:
        return set(snapshot.keys())
    return {
        obj_id
        for obj_id, rec in snapshot.items()
        if eval_filter(filter_expr, rec.metadata.to_filter_dict())
    }


def exact_top_k(
    snapshot: Snapshot,
    query_vector: list[float],
    top_k: int,
    filter_expr: FilterExpr | None = None,
) -> list[int]:
    """Profile A exact cosine search with deterministic tie-breaking by ascending ID."""
    eligible_ids = eligible_set(snapshot, filter_expr)
    scored = [
        (round(cosine_distance(query_vector, snapshot[oid].vector), 12), oid)
        for oid in eligible_ids
    ]
    scored.sort(key=lambda pair: (pair[0], pair[1]))
    return [oid for _, oid in scored[:top_k]]


def _record_from_inputs(obj_id: int, inputs: dict[str, Any]) -> AbstractRecord | None:
    if "record" in inputs and isinstance(inputs["record"], dict):
        return AbstractRecord.model_validate(inputs["record"])
    if "vector" in inputs and "metadata" in inputs and "version" in inputs:
        meta = (
            inputs["metadata"]
            if isinstance(inputs["metadata"], MetadataRecord)
            else MetadataRecord.model_validate(inputs["metadata"])
        )
        return AbstractRecord(
            id=obj_id,
            vector=list(inputs["vector"]),
            metadata=meta,
            version=int(inputs["version"]),
        )
    return None


def _apply_write_to_snapshot(snapshot: Snapshot, entry: TraceEntry) -> Snapshot:
    if not isinstance(entry.object_id, int):
        return dict(snapshot)
    oid = entry.object_id
    next_snap = dict(snapshot)

    if entry.operation_type == OperationType.DELETE:
        next_snap.pop(oid, None)
        return next_snap

    if entry.operation_type in {
        OperationType.INSERT,
        OperationType.UPSERT_OVERRIDE,
        OperationType.UPDATE_OBJECT,
    }:
        rec = _record_from_inputs(oid, entry.inputs)
        if rec is not None:
            next_snap[oid] = rec
        return next_snap

    if entry.operation_type == OperationType.UPSERT_MERGE:
        existing = next_snap.get(oid)
        rec = _record_from_inputs(oid, entry.inputs)
        if rec is not None:
            next_snap[oid] = rec
        elif existing is not None:
            new_vec = entry.inputs.get("vector", existing.vector)
            new_ver = int(entry.inputs.get("version", existing.version))
            merged_meta = existing.metadata.model_dump()
            if isinstance(entry.inputs.get("metadata"), dict):
                merged_meta.update(entry.inputs["metadata"])
            next_snap[oid] = AbstractRecord(
                id=oid,
                vector=list(new_vec),
                metadata=MetadataRecord.model_validate(merged_meta),
                version=new_ver,
            )
        return next_snap

    return next_snap


def _snapshot_signature(snap: Snapshot) -> tuple[tuple[int, int], ...]:
    return tuple(sorted((oid, rec.version) for oid, rec in snap.items()))


def check_trace_model_a(
    entries: list[TraceEntry],
    filters_by_op: dict[int, FilterExpr] | None = None,
    strong_contract: bool = True,
    max_branches: int = 64,
) -> ModelCheckReport:
    """Evaluate P1-P7 over an execution trace using explicit branching snapshots."""
    filters = filters_by_op or {}
    sorted_entries = sorted(entries, key=lambda e: (e.invoke_ts, e.operation_id))

    possible_states: list[Snapshot] = [{}]
    seen_versions: dict[int, set[int]] = {}
    session_max_ver: dict[tuple[str, int], int] = {}
    findings: list[PropertyCheckFinding] = []
    states_explored = 1
    saw_indeterminate = False

    for entry in sorted_entries:
        op_type = entry.operation_type

        # --- Write operations ---
        if op_type in {
            OperationType.INSERT,
            OperationType.UPSERT_OVERRIDE,
            OperationType.UPSERT_MERGE,
            OperationType.UPDATE_OBJECT,
            OperationType.DELETE,
        }:
            if isinstance(entry.object_id, int) and "version" in entry.inputs:
                seen_versions.setdefault(entry.object_id, set()).add(int(entry.inputs["version"]))

            if entry.operation_status == OperationStatus.ABORTED:
                continue

            if entry.operation_status == OperationStatus.OK:
                next_list = [_apply_write_to_snapshot(s, entry) for s in possible_states]
            else:
                # INDETERMINATE: keep both S_old and S_new
                saw_indeterminate = True
                next_list = []
                for s in possible_states:
                    next_list.append(s)
                    next_list.append(_apply_write_to_snapshot(s, entry))

            dedup: dict[tuple[tuple[int, int], ...], Snapshot] = {}
            for s in next_list:
                dedup[_snapshot_signature(s)] = s
            possible_states = list(dedup.values())[:max_branches]
            states_explored += len(possible_states)
            continue

        # --- Read / Search operations ---
        if entry.operation_status != OperationStatus.OK:
            continue

        # P2: Whole-Object Visibility (torn state check on single read)
        obs = entry.observed_version
        if (
            obs.get("v_ver") is not None
            and obs.get("m_ver") is not None
            and obs["v_ver"] != obs["m_ver"]
        ):
            findings.append(
                PropertyCheckFinding(
                    operation_id=entry.operation_id,
                    property_id=PropertyID.P2,
                    label=VerdictLabel.VIOLATION_V if strong_contract else VerdictLabel.VIOLATION_R,
                    reason=f"Torn object observed: v_ver={obs['v_ver']} != m_ver={obs['m_ver']}.",
                )
            )

        # P6 & P7: Version Binding + Monotonic Reads within Session_ID
        if isinstance(entry.object_id, int) and "tag_obs" in obs and obs["tag_obs"] is not None:
            tag_obs = int(obs["tag_obs"])
            oid = entry.object_id
            if tag_obs not in seen_versions.get(oid, set()):
                findings.append(
                    PropertyCheckFinding(
                        operation_id=entry.operation_id,
                        property_id=PropertyID.P6,
                        label=VerdictLabel.VIOLATION_V if strong_contract else VerdictLabel.VIOLATION_R,
                        reason=f"Phantom/unwritten tag tau={tag_obs} observed for id={oid}.",
                    )
                )
            sess_key = (entry.session_id, oid)
            prev_ver = session_max_ver.get(sess_key)
            if prev_ver is not None and tag_obs < prev_ver and strong_contract:
                findings.append(
                    PropertyCheckFinding(
                        operation_id=entry.operation_id,
                        property_id=PropertyID.P7,
                        label=VerdictLabel.VIOLATION_V,
                        reason=f"Monotonic read violated in session {entry.session_id}: {tag_obs} < {prev_ver}.",
                    )
                )
            session_max_ver[sess_key] = max(prev_ver or tag_obs, tag_obs)

        # P3, P4, P5 on GET / QUERY_EXACT / SEARCH_EXACT / SEARCH_ANN
        if op_type == OperationType.GET and isinstance(entry.object_id, int):
            oid = entry.object_id
            found = bool(entry.outputs.get("exists", entry.outputs.get("record") is not None))
            if strong_contract and not any((oid in s) == found for s in possible_states):
                label = VerdictLabel.INDETERMINATE if saw_indeterminate else VerdictLabel.VIOLATION_V
                findings.append(
                    PropertyCheckFinding(
                        operation_id=entry.operation_id,
                        property_id=PropertyID.P5 if found else PropertyID.P1,
                        label=label,
                        reason=f"GET(id={oid}) exists={found} incompatible with all reference snapshots.",
                    )
                )

        if op_type in {OperationType.QUERY_EXACT, OperationType.SEARCH_EXACT, OperationType.SEARCH_ANN}:
            returned_ids = [int(x) for x in entry.outputs.get("ids", [])]
            f_expr = filters.get(entry.operation_id)

            # P3: Filter Soundness (mandatory for BOTH Exact and ANN against S_ref)
            if strong_contract:
                for rid in returned_ids:
                    if not any(
                        rid in s and (f_expr is None or eval_filter(f_expr, s[rid].metadata.to_filter_dict()))
                        for s in possible_states
                    ):
                        label = VerdictLabel.INDETERMINATE if saw_indeterminate else VerdictLabel.VIOLATION_V
                        findings.append(
                            PropertyCheckFinding(
                                operation_id=entry.operation_id,
                                property_id=PropertyID.P3,
                                label=label,
                                reason=f"Returned id={rid} fails filter soundness against all valid S_ref snapshots.",
                            )
                        )

            # P4: Filter Completeness (ONLY Exact Mode; ANN is N/A)
            if strong_contract and op_type in {OperationType.QUERY_EXACT, OperationType.SEARCH_EXACT}:
                k_limit = entry.inputs.get("top_k")
                ret_set = set(returned_ids)
                completeness_ok = False
                for s in possible_states:
                    elig = eligible_set(s, f_expr)
                    if k_limit is None or len(elig) <= int(k_limit):
                        if ret_set == elig:
                            completeness_ok = True
                            break
                    else:
                        if len(ret_set) == int(k_limit) and ret_set.issubset(elig):
                            completeness_ok = True
                            break
                if not completeness_ok:
                    label = VerdictLabel.INDETERMINATE if saw_indeterminate else VerdictLabel.VIOLATION_V
                    findings.append(
                        PropertyCheckFinding(
                            operation_id=entry.operation_id,
                            property_id=PropertyID.P4,
                            label=label,
                            reason=f"Exact search returned {sorted(ret_set)}, failing P4 completeness.",
                        )
                    )

    if any(f.label == VerdictLabel.VIOLATION_V for f in findings):
        overall = VerdictLabel.VIOLATION_V
    elif any(f.label == VerdictLabel.VIOLATION_R for f in findings):
        overall = VerdictLabel.VIOLATION_R
    elif any(f.label == VerdictLabel.INDETERMINATE for f in findings) or (
        saw_indeterminate and not findings and any(e.operation_status == OperationStatus.INDETERMINATE for e in sorted_entries)
    ):
        overall = VerdictLabel.INDETERMINATE
    else:
        overall = VerdictLabel.PASS

    return ModelCheckReport(
        model_name="ReferenceModelA_StateMachine",
        overall_label=overall,
        findings=findings,
        states_explored=states_explored,
    )
