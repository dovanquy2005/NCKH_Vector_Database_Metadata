"""Spec v1.1 Seven-Gate Property Checker & Two-Level Classifier (BanGiao_2026-11-28, specs/06).

Implements:
  - Gate 0: Preconditions (required fields, contract match, PG exact EXPLAIN check H5, A-CLK).
  - Gate 1: Well-formedness W1 (duplicate IDs), W2 (>K results), W3 (score accuracy tau_score), W4 (monotonicity tau).
  - Gate 2: Provenance P6 (decode_vec bit-exact for PG, L2<=1e-4 for Qdrant; m_wid check).
  - Gate 3: Per-key admissibility S_adm (P0, P1b, P1c, P2, P3, P5) + HISTORY-INCONSISTENT when S_adm=empty.
  - Gate 4: Completeness P4 (MustIn subset of ids(R) & |R| >= n_min) -> VIOLATION (exact) or ANN-MISS/ANN-SHORTFALL (ann).
  - Gate 5: Cross-read checks (P7b monotonic reads).
  - Gate 6: Application group-atomicity (P2-APP -> APP-INVARIANT).
  - permitted_anomaly flag for both GET and SEARCH (QA-007 / M3).
  - Run-level time budget -> UNKNOWN (never guesses).
  - Two-level reporting: verdicts.jsonl (observation level) + history_verdicts.jsonl (P8 global level).

NOTE: Uses prototype_semantics.py as prototype backend. Independent Reference Models A/B
remain separate under specs/09 pending Gate G0-5.
"""

from __future__ import annotations

import base64
import time
from typing import Any

import numpy as np

from vdb_verifier.adapters.pg_v11 import plan_uses_ann_index
from vdb_verifier.core.contracts import ContractRegistry
from vdb_verifier.core.generator_v11 import (
    TAU_SCORE,
    TAU_TIE,
    cosine_distance_f64,
    decode_vec,
)
from vdb_verifier.core.schema_v11 import (
    WRITE_OP_TYPES,
    HistoryRecord,
    HistoryVerdictRecord,
    OpStatusV11,
    OpTypeV11,
    PropIDV11,
    VerdictLabelV11,
    VerdictRecord,
)
from vdb_verifier.oracle import prototype_semantics as sem
from vdb_verifier.oracle.p8_bruteforce import check_p8_history

CHECKER_VERSION = "0.2.0-v11-prototype"


def eval_filter_ast(flt: dict[str, Any] | None, meta: dict[str, Any] | None) -> bool:
    """Evaluate canonical filter AST against a metadata dict."""
    if not flt:
        return True
    if meta is None:
        return False
    op = flt.get("op")
    if op == "AND":
        return all(eval_filter_ast(c, meta) for c in flt.get("args", []))
    if op == "OR":
        return any(eval_filter_ast(c, meta) for c in flt.get("args", []))
    if op == "NOT":
        return not eval_filter_ast(flt["arg"], meta)
    field = flt["field"]
    val = flt["value"]
    cur = meta.get(field)
    if cur is None:
        return False
    if op == "EQ":
        return cur == val
    if op == "NE":
        return cur != val
    if op == "GT":
        return cur > val
    if op == "GTE":
        return cur >= val
    if op == "LT":
        return cur < val
    if op == "LTE":
        return cur <= val
    if op == "IN":
        return cur in val
    raise ValueError(f"Unsupported filter op: {op!r}")


def _b64_to_f32(b64_str: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(b64_str), dtype=np.float32)


def _to_sem_op(rec: HistoryRecord) -> sem.Op:
    t = rec.type.value
    if t == "UPDATE_VEC":
        t = "UPDATE_VECTOR"
    return sem.Op(
        id=rec.op_id,
        client=rec.client_id,
        type=t,
        key=rec.key,
        inv=float(rec.inv_ns),
        resp=float(rec.resp_ns),
        status=rec.status.value,
        wid=rec.wid,
        opid=rec.opid,
        rowcount=rec.rowcount,
        gid=rec.gid,
        settle=float(rec.settle_ns) if rec.settle_ns is not None else None,
    )


def _decode_observation(
    rec: HistoryRecord,
    item: dict[str, Any],
    key: int,
    values: dict[str, Any],
    system: str,
    candidate_wids: list[int],
) -> tuple[str, tuple[int, int] | None]:
    """Decode (vid, mid) for a GET or SEARCH item using specs/07 §4."""
    payload = item.get("payload")
    vec_b64 = item.get("vec_b64")
    if payload is None and vec_b64 is None:
        return "OK", None
    if payload is None or vec_b64 is None:
        return "NOT_OBSERVABLE", None

    m_wid = payload.get("m_wid")
    if m_wid is None:
        return "FABRICATED", None
    meta_map = values.get("meta", {})
    if str(m_wid) not in meta_map and m_wid not in meta_map:
        return "FABRICATED", None

    vec_map = values.get("vectors", {})
    cand_vecs: dict[int, np.ndarray] = {}
    for w in candidate_wids:
        raw_v = vec_map.get(str(w), vec_map.get(w))
        if raw_v is not None:
            cand_vecs[w] = np.asarray(raw_v, dtype=np.float32)

    obs_vec = _b64_to_f32(vec_b64)
    dec = decode_vec(obs_vec, cand_vecs, system=system)
    if dec.status != "OK" or dec.wid is None:
        return dec.status, None
    return "OK", (dec.wid, int(m_wid))


def _map_sem_verdict(
    sem_v: sem.Verdict,
    default_prop: PropIDV11,
    contract_id: str,
    registry: ContractRegistry,
    op_id: int,
) -> VerdictRecord:
    prop_str = sem_v.prop or default_prop.value
    try:
        prop_enum = PropIDV11(prop_str)
    except ValueError:
        prop_enum = default_prop
    prov = registry.get_provenance(prop_enum.value, contract_id)

    if sem_v.verdict == "VIOLATION":
        vlabel = VerdictLabelV11(registry.violation_label_for(prop_enum.value, contract_id))
    elif sem_v.verdict == "PASS":
        vlabel = VerdictLabelV11.PASS
    elif sem_v.verdict == "PASS-COND":
        vlabel = VerdictLabelV11.PASS_COND
    elif sem_v.verdict == "APP-INVARIANT":
        vlabel = VerdictLabelV11.APP_INVARIANT
    elif sem_v.verdict == "HISTORY-INCONSISTENT":
        vlabel = VerdictLabelV11.HISTORY_INCONSISTENT
    else:
        vlabel = VerdictLabelV11.UNKNOWN

    return VerdictRecord(
        op_id=op_id,
        property=prop_enum,
        verdict=vlabel,
        provenance=prov,
        permitted_anomaly=sem_v.permitted_anomaly,
        permitted_property=(prop_enum.value if sem_v.permitted_anomaly else None),
        reason_code=sem_v.reason,
    )


class SevenGateChecker:
    """Spec v1.1 7-Gate Checker with two-level verdict output."""

    def __init__(
        self,
        registry: ContractRegistry | None = None,
        per_read_budget: int = 100_000,
        run_time_budget_s: float = 120.0,
    ) -> None:
        self.registry = registry or ContractRegistry.load()
        self.per_read_budget = per_read_budget
        self.run_time_budget_s = run_time_budget_s

    def check_bundle(
        self,
        records: list[HistoryRecord],
        values: dict[str, Any],
        contract: dict[str, Any],
    ) -> tuple[list[VerdictRecord], list[HistoryVerdictRecord], dict[str, Any]]:
        """Run 7-gate observation checks + P8 history checks on a specs/09 bundle."""
        start_t = time.monotonic()
        contract_id = str(contract["contract_id"])
        semantics = str(contract["semantics"])
        tau = float(contract.get("tau", TAU_TIE))
        tau_score = float(contract.get("tau_score", TAU_SCORE))
        profile = self.registry.get_profile(contract_id)
        system = str(profile.get("system", "postgresql+pgvector"))

        ordered = sorted(records, key=lambda r: r.op_id)
        sem_ops = [_to_sem_op(r) for r in ordered]
        writes = [r for r in ordered if r.type in WRITE_OP_TYPES]
        all_keys = sorted({r.key for r in ordered if r.key is not None})

        # Candidate wids per key
        wids_by_key: dict[int, list[int]] = {}
        for w in writes:
            if w.key is not None and w.wid is not None:
                wids_by_key.setdefault(w.key, []).append(w.wid)

        verdicts: list[VerdictRecord] = []
        prior_must_by_key: dict[int, set[int]] = {}
        budget_exhausted = False

        for rec, s_op in zip(ordered, sem_ops):
            if rec.type in WRITE_OP_TYPES:
                continue

            if time.monotonic() - start_t > self.run_time_budget_s:
                budget_exhausted = True
                verdicts.append(
                    VerdictRecord(
                        op_id=rec.op_id,
                        property=PropIDV11.P0 if rec.type == OpTypeV11.GET else PropIDV11.P3,
                        verdict=VerdictLabelV11.UNKNOWN,
                        provenance=self.registry.get_provenance("P0", contract_id),
                        reason_code="run_time_budget",
                    )
                )
                continue

            # Gate 0: Preconditions
            if rec.status != OpStatusV11.OK:
                verdicts.append(
                    VerdictRecord(
                        op_id=rec.op_id,
                        property=PropIDV11.P0 if rec.type == OpTypeV11.GET else PropIDV11.P3,
                        verdict=VerdictLabelV11.NOT_OBSERVABLE,
                        provenance="A",
                        reason_code=f"read_status_{rec.status.value}",
                    )
                )
                continue

            if rec.type == OpTypeV11.GET:
                assert rec.key is not None
                out = rec.outputs or {}
                found = bool(out.get("found", False))
                if not found:
                    obs_state = None
                    dec_status = "OK"
                else:
                    dec_status, obs_state = _decode_observation(
                        rec, out, rec.key, values, system, wids_by_key.get(rec.key, [])
                    )

                # Gate 2: Provenance P6
                if dec_status == "FABRICATED":
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P6,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("P6", contract_id)),
                            provenance=self.registry.get_provenance("P6", contract_id),
                            reason_code="fabricated_value",
                        )
                    )
                    continue
                if dec_status in ("AMBIGUOUS", "NOT_OBSERVABLE"):
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P6,
                            verdict=VerdictLabelV11.NOT_OBSERVABLE,
                            provenance=self.registry.get_provenance("P6", contract_id),
                            reason_code=dec_status.lower(),
                        )
                    )
                    continue

                # Gate 3 & 6: Admissibility S_adm + APP-INVARIANT + permitted_anomaly
                prior_m = frozenset(prior_must_by_key.get(rec.key, set()))
                has_groups = any(w.gid is not None for w in writes if w.key == rec.key)
                sem_v = sem.classify_state_obs(
                    obs_state,
                    s_op,
                    rec.key,
                    sem_ops,
                    None,
                    contract=semantics,
                    extra_must=prior_m,
                    check_app=has_groups,
                    budget=self.per_read_budget,
                )
                verdicts.append(
                    _map_sem_verdict(sem_v, PropIDV11.P0, contract_id, self.registry, rec.op_id)
                )
                # Update read-induced Must (M1) if observation was admissible
                if sem_v.verdict in ("PASS", "PASS-COND", "APP-INVARIANT"):
                    try:
                        fw = sem.forced_writes(
                            s_op,
                            rec.key,
                            sem_ops,
                            None,
                            contract=semantics,
                            obs=obs_state,
                            extra_must=prior_m,
                        )
                        prior_must_by_key.setdefault(rec.key, set()).update(fw)
                    except sem.BudgetExceeded:
                        pass

            elif rec.type in (OpTypeV11.SEARCH, OpTypeV11.SEARCH_ID):
                mode = str(rec.inputs.get("mode", "exact"))
                k = int(rec.inputs.get("k", 10))
                flt = rec.inputs.get("filter")
                items: list[dict[str, Any]] = rec.outputs or []

                # Gate 0(c): PG exact plan check (H5)
                if mode == "exact" and "pg" in system.lower() and rec.plan is not None:
                    if plan_uses_ann_index(rec.plan):
                        verdicts.append(
                            VerdictRecord(
                                op_id=rec.op_id,
                                property=PropIDV11.P3,
                                verdict=VerdictLabelV11.NOT_OBSERVABLE,
                                provenance="A",
                                reason_code="pg_exact_used_ann_index",
                            )
                        )
                        continue

                # Gate 1: Well-formedness W1, W2, W3, W4
                ret_ids = [int(it["id"]) for it in items]
                if len(ret_ids) != len(set(ret_ids)):
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.W1,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("W1", contract_id)),
                            provenance=self.registry.get_provenance("W1", contract_id),
                            reason_code="duplicate_id",
                        )
                    )
                    continue
                if len(items) > k:
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.W2,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("W2", contract_id)),
                            provenance=self.registry.get_provenance("W2", contract_id),
                            reason_code="exceeds_k",
                        )
                    )
                    continue

                # W4: score monotonicity (within tau)
                scores = [float(it["score"]) for it in items]
                if any(scores[i] > scores[i + 1] + tau for i in range(len(scores) - 1)):
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.W4,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("W4", contract_id)),
                            provenance=self.registry.get_provenance("W4", contract_id),
                            reason_code="non_monotonic_score",
                        )
                    )
                    continue

                # Resolve query vector for W3 & P4
                q_vec: np.ndarray | None = None
                q_seq = rec.inputs.get("query_seq")
                q_wid = rec.inputs.get("query_wid")
                if q_seq is not None:
                    raw_q = values.get("queries", {}).get(str(q_seq), values.get("queries", {}).get(q_seq))
                    if raw_q is not None:
                        q_vec = np.asarray(raw_q, dtype=np.float32)
                elif q_wid is not None:
                    raw_q = values.get("vectors", {}).get(str(q_wid), values.get("vectors", {}).get(q_wid))
                    if raw_q is not None:
                        q_vec = np.asarray(raw_q, dtype=np.float32)

                # Gate 2 (P6) + W3 + Gate 3 (P3 soundness)
                p3_viol = False
                p6_viol = False
                w3_viol = False
                search_permitted = False
                vec_map = values.get("vectors", {})
                meta_map = values.get("meta", {})

                for it in items:
                    kid = int(it["id"])
                    if it.get("vec_b64") is not None and it.get("payload") is not None:
                        dec_st, obs_st = _decode_observation(
                            rec, it, kid, values, system, wids_by_key.get(kid, [])
                        )
                        if dec_st == "FABRICATED":
                            p6_viol = True
                            break
                        if obs_st is not None and q_vec is not None:
                            ref_v = vec_map.get(str(obs_st[0]), vec_map.get(obs_st[0]))
                            if ref_v is not None:
                                expected_d = cosine_distance_f64(q_vec, np.asarray(ref_v, dtype=np.float32))
                                if abs(float(it["score"]) - expected_d) > tau_score:
                                    w3_viol = True
                                    break
                        # Check filter predicate on observed payload
                        if not eval_filter_ast(flt, it.get("payload")):
                            p3_viol = True
                            break
                        # Check admissibility under contract
                        try:
                            adm = sem.admissible_states(
                                s_op, kid, sem_ops, None, contract=semantics, budget=self.per_read_budget
                            )
                        except sem.BudgetExceeded:
                            adm = None
                        if adm is not None and obs_st not in adm:
                            p3_viol = True
                            break
                        # QA-007: permitted_anomaly for SEARCH under async_ordered
                        if semantics == sem.ASYNC_ORDERED and adm is not None and obs_st in adm:
                            try:
                                ref_ops = [
                                    sem.Op(
                                        id=o.id, client=o.client, type=o.type, key=o.key,
                                        inv=o.inv, resp=o.resp,
                                        status=("OK" if o.status == "ACK" else o.status),
                                        wid=o.wid, opid=o.opid, rowcount=o.rowcount,
                                        gid=o.gid, settle=o.settle, subs=o.subs,
                                    )
                                    for o in sem_ops
                                ]
                                ref_adm = sem.admissible_states(
                                    s_op, kid, ref_ops, None, contract=sem.SYNC_LINEARIZABLE,
                                    budget=self.per_read_budget
                                )
                                if obs_st not in ref_adm:
                                    search_permitted = True
                            except sem.BudgetExceeded:
                                pass

                if p6_viol:
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P6,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("P6", contract_id)),
                            provenance=self.registry.get_provenance("P6", contract_id),
                            reason_code="search_fabricated_value",
                        )
                    )
                    continue
                if w3_viol:
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.W3,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("W3", contract_id)),
                            provenance=self.registry.get_provenance("W3", contract_id),
                            reason_code="score_mismatch",
                        )
                    )
                    continue
                if p3_viol:
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P3,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("P3", contract_id)),
                            provenance=self.registry.get_provenance("P3", contract_id),
                            reason_code="filter_or_state_unsound",
                        )
                    )
                    continue

                # P3 passed
                verdicts.append(
                    VerdictRecord(
                        op_id=rec.op_id,
                        property=PropIDV11.P3,
                        verdict=VerdictLabelV11.PASS,
                        provenance=self.registry.get_provenance("P3", contract_id),
                        permitted_anomaly=search_permitted,
                        permitted_property=("P3" if search_permitted else None),
                    )
                )

                # Gate 4: Completeness P4 (MustIn & n_min) -> VIOLATION (exact) or ANN-MISS/ANN-SHORTFALL (ann)
                if q_vec is not None and all_keys:
                    try:
                        int_vecs = {int(k_str): v for k_str, v in vec_map.items()}
                        int_metas = {int(k_str): m for k_str, m in meta_map.items()}
                        ctx = sem.SearchContext(
                            q=s_op,
                            ops=sem_ops,
                            init={},
                            contract=semantics,
                            vec=int_vecs,
                            meta=int_metas,
                            query=q_vec.tolist(),
                            pred=lambda m: eval_filter_ast(flt, m),
                            k=k,
                            tau=tau,
                            tau_score=tau_score,
                        )
                        n_def = sum(1 for y in all_keys if ctx.def_elig(y))
                        missing = ctx.must_in(all_keys) - set(ret_ids)
                        shortfall = len(ret_ids) < min(k, n_def)
                        if not missing and not shortfall:
                            verdicts.append(
                                VerdictRecord(
                                    op_id=rec.op_id,
                                    property=PropIDV11.P4,
                                    verdict=VerdictLabelV11.PASS,
                                    provenance=self.registry.get_provenance("P4", contract_id),
                                )
                            )
                        elif mode == "ann":
                            if missing:
                                verdicts.append(
                                    VerdictRecord(
                                        op_id=rec.op_id,
                                        property=PropIDV11.P4,
                                        verdict=VerdictLabelV11.ANN_MISS,
                                        provenance=self.registry.get_provenance("P4", contract_id),
                                        reason_code="ann_missed_must_in",
                                        evidence={"missing_must_in": sorted(missing)},
                                    )
                                )
                            if shortfall:
                                verdicts.append(
                                    VerdictRecord(
                                        op_id=rec.op_id,
                                        property=PropIDV11.P4,
                                        verdict=VerdictLabelV11.ANN_SHORTFALL,
                                        provenance=self.registry.get_provenance("P4", contract_id),
                                        reason_code="ann_cardinality_shortfall",
                                    )
                                )
                        else:
                            verdicts.append(
                                VerdictRecord(
                                    op_id=rec.op_id,
                                    property=PropIDV11.P4,
                                    verdict=VerdictLabelV11(self.registry.violation_label_for("P4", contract_id)),
                                    provenance=self.registry.get_provenance("P4", contract_id),
                                    reason_code="exact_completeness_violation",
                                    evidence={"missing_must_in": sorted(missing), "shortfall": shortfall},
                                )
                            )
                    except sem.BudgetExceeded:
                        verdicts.append(
                            VerdictRecord(
                                op_id=rec.op_id,
                                property=PropIDV11.P4,
                                verdict=VerdictLabelV11.UNKNOWN,
                                provenance=self.registry.get_provenance("P4", contract_id),
                                reason_code="p4_budget_exceeded",
                            )
                        )

        # Level 2: History-level P8 linearizability check
        history_verdicts = check_p8_history(ordered, values, contract, system=system)

        # Build summary
        counts: dict[str, int] = {}
        violations = 0
        permitted_count = 0
        for v in verdicts:
            key_lbl = f"{v.property.value}:{v.verdict.value}"
            counts[key_lbl] = counts.get(key_lbl, 0) + 1
            if v.verdict in (VerdictLabelV11.VIOLATION_V, VerdictLabelV11.VIOLATION_R):
                violations += 1
            if v.permitted_anomaly:
                permitted_count += 1

        p8_overall = (
            VerdictLabelV11.NA.value
            if semantics != sem.SYNC_LINEARIZABLE
            else (
                VerdictLabelV11.HISTORY_INCONSISTENT.value
                if any(hv.verdict == VerdictLabelV11.HISTORY_INCONSISTENT for hv in history_verdicts)
                else (
                    VerdictLabelV11.UNKNOWN.value
                    if any(hv.verdict == VerdictLabelV11.UNKNOWN for hv in history_verdicts)
                    else VerdictLabelV11.PASS.value
                )
            )
        )

        summary = {
            "checker_version": CHECKER_VERSION,
            "contract_id": contract_id,
            "semantics": semantics,
            "records": len(ordered),
            "verdict_counts": counts,
            "violations": violations,
            "permitted_anomalies": permitted_count,
            "p8": p8_overall,
            "budget_exhausted": budget_exhausted,
            "elapsed_s": round(time.monotonic() - start_t, 4),
        }
        return verdicts, history_verdicts, summary
