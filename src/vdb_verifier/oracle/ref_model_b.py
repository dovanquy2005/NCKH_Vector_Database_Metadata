"""Independent Reference Model B: Per-Key Version-Interval Constraint Model.

Independently implemented without global branching snapshots (Section 8.1 Layer 1)
to cross-verify Reference Model A via differential testing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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
from vdb_verifier.oracle.ref_model_a import ModelCheckReport, PropertyCheckFinding


@dataclass(frozen=True, slots=True)
class _WriteEvent:
    operation_id: int
    invoke_ts: int
    response_ts: int
    status: OperationStatus
    record: AbstractRecord | None  # None represents DELETE


def _extract_record(obj_id: int, inputs: dict[str, Any], prev: AbstractRecord | None) -> AbstractRecord | None:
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
    if prev is not None:
        merged_meta = prev.metadata.model_dump()
        if isinstance(inputs.get("metadata"), dict):
            merged_meta.update(inputs["metadata"])
        return AbstractRecord(
            id=obj_id,
            vector=list(inputs.get("vector", prev.vector)),
            metadata=MetadataRecord.model_validate(merged_meta),
            version=int(inputs.get("version", prev.version)),
        )
    return None


def _admissible_states_for_key(
    events: list[_WriteEvent],
    read_invoke_ts: int,
    read_response_ts: int,
) -> list[AbstractRecord | None]:
    """Compute all admissible states (record or None=deleted) for one key at read time."""
    # Events strictly completed before read started, ordered chronologically
    prior_events = [e for e in events if e.response_ts < read_invoke_ts]
    prior_events.sort(key=lambda e: (e.invoke_ts, e.operation_id))

    # Start from bot (None) and track admissible values
    admissible: list[AbstractRecord | None] = [None]
    for ev in prior_events:
        if ev.status == OperationStatus.OK:
            admissible = [ev.record]
        elif ev.status == OperationStatus.INDETERMINATE and ev.record not in admissible:
            admissible.append(ev.record)

    # Also include concurrent OK / INDETERMINATE writes overlapping [read_invoke_ts, read_response_ts]
    concurrent_events = [
        e
        for e in events
        if e.response_ts >= read_invoke_ts and e.invoke_ts <= read_response_ts
    ]
    for ev in concurrent_events:
        if ev.status in {OperationStatus.OK, OperationStatus.INDETERMINATE} and ev.record not in admissible:
            admissible.append(ev.record)

    return admissible


def check_trace_model_b(
    entries: list[TraceEntry],
    filters_by_op: dict[int, FilterExpr] | None = None,
    strong_contract: bool = True,
) -> ModelCheckReport:
    """Evaluate P1-P7 using per-key version-interval constraints (independent of Model A)."""
    filters = filters_by_op or {}
    sorted_entries = sorted(entries, key=lambda e: (e.invoke_ts, e.operation_id))

    timelines: dict[int, list[_WriteEvent]] = {}
    all_written_versions: dict[int, set[int]] = {}
    latest_known_record: dict[int, AbstractRecord | None] = {}
    saw_indeterminate = False

    # Pass 1: build per-key write timelines
    for entry in sorted_entries:
        if entry.operation_type not in {
            OperationType.INSERT,
            OperationType.UPSERT_OVERRIDE,
            OperationType.UPSERT_MERGE,
            OperationType.UPDATE_OBJECT,
            OperationType.DELETE,
        }:
            continue
        if not isinstance(entry.object_id, int):
            continue
        oid = entry.object_id
        if "version" in entry.inputs:
            all_written_versions.setdefault(oid, set()).add(int(entry.inputs["version"]))
        if entry.operation_status == OperationStatus.ABORTED:
            continue
        if entry.operation_status == OperationStatus.INDETERMINATE:
            saw_indeterminate = True

        rec = (
            None
            if entry.operation_type == OperationType.DELETE
            else _extract_record(oid, entry.inputs, latest_known_record.get(oid))
        )
        if entry.operation_status == OperationStatus.OK:
            latest_known_record[oid] = rec
        timelines.setdefault(oid, []).append(
            _WriteEvent(
                operation_id=entry.operation_id,
                invoke_ts=entry.invoke_ts,
                response_ts=entry.response_ts,
                status=entry.operation_status,
                record=rec,
            )
        )

    # Pass 2: verify every read/search against per-key intervals
    findings: list[PropertyCheckFinding] = []
    session_floor: dict[tuple[str, int], int] = {}
    checks_count = 0

    for entry in sorted_entries:
        if entry.operation_status != OperationStatus.OK:
            continue
        op_type = entry.operation_type
        if op_type in {
            OperationType.INSERT,
            OperationType.UPSERT_OVERRIDE,
            OperationType.UPSERT_MERGE,
            OperationType.UPDATE_OBJECT,
            OperationType.DELETE,
        }:
            continue

        checks_count += 1
        obs = entry.observed_version

        # P2: Whole-Object Visibility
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
                    reason=f"Torn state detected by Model B: v_ver={obs['v_ver']} != m_ver={obs['m_ver']}.",
                )
            )

        # P6 & P7
        if isinstance(entry.object_id, int) and "tag_obs" in obs and obs["tag_obs"] is not None:
            tag_obs = int(obs["tag_obs"])
            oid = entry.object_id
            if tag_obs not in all_written_versions.get(oid, set()):
                findings.append(
                    PropertyCheckFinding(
                        operation_id=entry.operation_id,
                        property_id=PropertyID.P6,
                        label=VerdictLabel.VIOLATION_V if strong_contract else VerdictLabel.VIOLATION_R,
                        reason=f"Unwritten tag tau={tag_obs} for id={oid}.",
                    )
                )
            s_key = (entry.session_id, oid)
            if s_key in session_floor and tag_obs < session_floor[s_key] and strong_contract:
                findings.append(
                    PropertyCheckFinding(
                        operation_id=entry.operation_id,
                        property_id=PropertyID.P7,
                        label=VerdictLabel.VIOLATION_V,
                        reason=f"Non-monotonic read in session {entry.session_id}: {tag_obs} < {session_floor[s_key]}.",
                    )
                )
            session_floor[s_key] = max(session_floor.get(s_key, tag_obs), tag_obs)

        # GET existence check (P1 / P5)
        if op_type == OperationType.GET and isinstance(entry.object_id, int) and strong_contract:
            oid = entry.object_id
            found = bool(entry.outputs.get("exists", entry.outputs.get("record") is not None))
            admissible = _admissible_states_for_key(
                timelines.get(oid, []), entry.invoke_ts, entry.response_ts
            )
            if not any((st is not None) == found for st in admissible):
                label = VerdictLabel.INDETERMINATE if saw_indeterminate else VerdictLabel.VIOLATION_V
                findings.append(
                    PropertyCheckFinding(
                        operation_id=entry.operation_id,
                        property_id=PropertyID.P5 if found else PropertyID.P1,
                        label=label,
                        reason=f"GET(id={oid}) exists={found} contradicts per-key interval constraints.",
                    )
                )

        # Search / Query checks (P3 & P4)
        if op_type in {OperationType.QUERY_EXACT, OperationType.SEARCH_EXACT, OperationType.SEARCH_ANN}:
            returned_ids = [int(x) for x in entry.outputs.get("ids", [])]
            f_expr = filters.get(entry.operation_id)

            if strong_contract:
                for rid in returned_ids:
                    admissible = _admissible_states_for_key(
                        timelines.get(rid, []), entry.invoke_ts, entry.response_ts
                    )
                    if not any(
                        st is not None
                        and (f_expr is None or eval_filter(f_expr, st.metadata.to_filter_dict()))
                        for st in admissible
                    ):
                        label = VerdictLabel.INDETERMINATE if saw_indeterminate else VerdictLabel.VIOLATION_V
                        findings.append(
                            PropertyCheckFinding(
                                operation_id=entry.operation_id,
                                property_id=PropertyID.P3,
                                label=label,
                                reason=f"Returned id={rid} fails P3 soundness under interval constraints.",
                            )
                        )

            if strong_contract and op_type in {OperationType.QUERY_EXACT, OperationType.SEARCH_EXACT}:
                ret_set = set(returned_ids)
                k_limit = entry.inputs.get("top_k")
                must_include: set[int] = set()
                may_include: set[int] = set()
                for oid, evs in timelines.items():
                    admissible = _admissible_states_for_key(evs, entry.invoke_ts, entry.response_ts)
                    matching = [
                        st is not None
                        and (f_expr is None or eval_filter(f_expr, st.metadata.to_filter_dict()))
                        for st in admissible
                    ]
                    if all(matching):
                        must_include.add(oid)
                        may_include.add(oid)
                    elif any(matching):
                        may_include.add(oid)

                ok = ret_set.issubset(may_include)
                if k_limit is None or len(may_include) <= int(k_limit):
                    ok = ok and must_include.issubset(ret_set)
                else:
                    ok = ok and len(ret_set) >= min(int(k_limit), len(must_include))

                if not ok:
                    label = VerdictLabel.INDETERMINATE if saw_indeterminate else VerdictLabel.VIOLATION_V
                    findings.append(
                        PropertyCheckFinding(
                            operation_id=entry.operation_id,
                            property_id=PropertyID.P4,
                            label=label,
                            reason=f"Exact search {sorted(ret_set)} fails P4 completeness (must={sorted(must_include)}).",
                        )
                    )

    if any(f.label == VerdictLabel.VIOLATION_V for f in findings):
        overall = VerdictLabel.VIOLATION_V
    elif any(f.label == VerdictLabel.VIOLATION_R for f in findings):
        overall = VerdictLabel.VIOLATION_R
    elif any(f.label == VerdictLabel.INDETERMINATE for f in findings) or (
        saw_indeterminate and not findings
    ):
        overall = VerdictLabel.INDETERMINATE
    else:
        overall = VerdictLabel.PASS

    return ModelCheckReport(
        model_name="ReferenceModelB_IntervalConstraint",
        overall_label=overall,
        findings=findings,
        states_explored=checks_count,
    )
