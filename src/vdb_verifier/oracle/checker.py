"""Spec v1.1 Seven-Gate Property Checker & Two-Level Classifier (BanGiao_2026-11-28, specs/06).

Implements:
  - Gate 0: Preconditions (required fields, contract match, PG exact EXPLAIN check H5, A-CLK).
  - Gate 1: Well-formedness W1 (duplicate IDs), W2 (>K results), W3 (score accuracy tau_score), W4 (monotonicity tau).
  - Gate 2: Provenance P6 (decode_vec bit-exact for PG, L2<=1e-4 for Qdrant; m_wid check).
  - Gate 3: Per-key admissibility S_adm (P0, P1b, P1c, P2, P3, P5) + HISTORY-INCONSISTENT when S_adm=empty.
  - Gate 4: Completeness P4 (MustIn subset of ids(R) & |R| >= n_min) -> VIOLATION (exact) or ANN-MISS/ANN-SHORTFALL (ann).
  - Gate 5: Cross-read checks (P7b monotonic reads via Must_read propagation in refmodel_a).
  - Gate 6: Application group-atomicity (P2-APP -> APP-INVARIANT).
  - permitted_anomaly flag for both GET and SEARCH (QA-007 / M3).
  - Run-level time budget -> UNKNOWN (never guesses).
  - Two-level reporting: verdicts.jsonl (observation level) + history_verdicts.jsonl (P8 global level).

Uses the Gate-G2-verified independent Reference Model A (`vdb_verifier.oracle.refmodel_a`)
as its semantic backend and writes `out_a.jsonl` alongside each run bundle when `out_a_path`
is provided.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from vdb_verifier.adapters.pg import plan_uses_ann_index
from vdb_verifier.core.contracts import ContractRegistry
from vdb_verifier.core.generator import (
    TAU_SCORE,
    TAU_TIE,
    cosine_distance_f64,
    decode_vec,
)
from vdb_verifier.core.schema import (
    WRITE_OP_TYPES,
    HistoryRecord,
    HistoryVerdictRecord,
    OpStatusV11,
    OpTypeV11,
    PropIDV11,
    VerdictLabelV11,
    VerdictRecord,
    load_bundle,
)
from vdb_verifier.oracle.p8_bruteforce import check_p8_history
from vdb_verifier.oracle.refmodel_a import evaluate_bundle, write_output
from vdb_verifier.oracle.refmodel_a.io_utils import (
    Bundle,
    Contract,
    Operation,
    Values,
    _default_epsilon_dec,
    _parse_vector,
)

CHECKER_VERSION = "1.0.0-refmodel-a"
SYNC_LINEARIZABLE = "sync_linearizable"
ASYNC_ORDERED = "async_ordered"


def eval_filter_ast(flt: dict[str, Any] | None, meta: dict[str, Any] | None) -> bool:
    """Đánh giá cây bộ lọc chuẩn hóa (AND/OR/NOT/EQ/NE/GT/GTE/LT/LTE/IN) trên dict metadata."""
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
    """Giải mã chuỗi base64 trong outputs của history.jsonl ngược lại thành mảng numpy float32."""
    return np.frombuffer(base64.b64decode(b64_str), dtype=np.float32)


def _decode_observation(
    rec: HistoryRecord,
    item: dict[str, Any],
    key: int,
    values: dict[str, Any],
    system: str,
    candidate_wids: list[int],
) -> tuple[str, tuple[int, int] | None]:
    """Cổng 2 (P6): giải mã 1 kết quả GET hoặc SEARCH thành cặp phiên bản (vid, mid) từ values.json."""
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


def _build_refmodel_bundle(
    ordered: list[HistoryRecord],
    values: dict[str, Any],
    contract: dict[str, Any],
) -> Bundle:
    """Chuyển đổi dữ liệu (records, values, contract) sang cấu trúc Bundle của Reference Model A."""
    contract_id = str(contract["contract_id"])
    semantics = str(contract["semantics"])
    tau = float(contract.get("tau", TAU_TIE))
    tau_score = float(contract.get("tau_score", TAU_SCORE))
    raw_eps = contract.get("epsilon_dec", contract.get("eps_dec"))
    epsilon_dec = _default_epsilon_dec(contract_id) if raw_eps is None else float(raw_eps)
    raw_wal = contract.get("wal_ordered")
    wal_ordered = (semantics == ASYNC_ORDERED) if raw_wal is None else bool(raw_wal)

    rm_contract = Contract(
        contract_id=contract_id,
        semantics=semantics,
        tau=tau,
        tau_score=tau_score,
        epsilon_dec=epsilon_dec,
        wal_ordered=wal_ordered,
    )

    raw_vectors = values.get("vectors") or {}
    raw_meta = values.get("meta") or {}
    raw_queries = values.get("queries") or {}

    dim = values.get("dim")
    if dim is None:
        sample = next(iter(raw_vectors.values()), None) or next(iter(raw_queries.values()), None)
        dim = len(sample) if sample is not None else 1
    dim = int(dim)

    vectors: dict[int, tuple[float, ...]] = {}
    vector_bytes: dict[int, bytes] = {}
    for k_raw, v_raw in raw_vectors.items():
        wid = int(k_raw)
        vec_list = v_raw.tolist() if hasattr(v_raw, "tolist") else list(v_raw)
        vec_t, packed = _parse_vector(vec_list, dim, f"vectors[{wid}]")
        vectors[wid] = vec_t
        vector_bytes[wid] = packed

    meta: dict[int, dict[str, Any]] = {int(k_raw): dict(m_raw) for k_raw, m_raw in raw_meta.items()}

    queries: dict[int, tuple[float, ...]] = {}
    for k_raw, q_raw in raw_queries.items():
        qseq = int(k_raw)
        q_list = q_raw.tolist() if hasattr(q_raw, "tolist") else list(q_raw)
        q_t, _ = _parse_vector(q_list, dim, f"queries[{qseq}]")
        queries[qseq] = q_t

    rm_values = Values(
        dim=dim,
        vectors=vectors,
        vector_bytes=vector_bytes,
        meta=meta,
        queries=queries,
    )

    rm_ops: list[Operation] = []
    for rec in ordered:
        t = rec.type.value
        if t == "UPDATE_VEC":
            t = "UPDATE_VECTOR"
        rm_ops.append(
            Operation(
                op_id=rec.op_id,
                op_type=t,
                key=rec.key,
                wid=rec.wid,
                gid=rec.gid,
                inv_ns=rec.inv_ns,
                resp_ns=rec.resp_ns,
                status=rec.status.value,
                opid=rec.opid,
                collection=rec.collection,
                shard=rec.shard,
                settle_ns=rec.settle_ns,
                retry_of=rec.retry_of,
                rowcount=rec.rowcount,
                inputs=rec.inputs or {},
                outputs=rec.outputs,
            )
        )

    return Bundle(contract=rm_contract, values=rm_values, operations=tuple(rm_ops))


def _parse_state_set(raw_states: list[Any] | None) -> set[tuple[int, int] | None] | None:
    """Chuyển danh sách trạng thái JSON từ out_a.jsonl (`null` hoặc `[vid, mid]`) sang tập Python."""
    if raw_states is None:
        return None
    out: set[tuple[int, int] | None] = set()
    for st in raw_states:
        if st is None:
            out.add(None)
        else:
            out.add((int(st[0]), int(st[1])))
    return out


def _is_group_torn_state(
    obs_state: tuple[int, int] | None,
    writes_k: list[HistoryRecord],
) -> bool:
    """Cổng 6 (P2-APP): kiểm tra trạng thái (vid, mid) có bị xé đôi giữa 2 lệnh cùng nhóm `gid` hay không."""
    if obs_state is None:
        return False
    vid, mid = obs_state

    # Gom các lệnh ghi cùng nhóm gid (chỉ xét nhóm có >= 2 lệnh khác loại vec/meta)
    groups: dict[int, list[HistoryRecord]] = {}
    wid_to_gid: dict[int, int] = {}
    for w in writes_k:
        if w.gid is not None and w.wid is not None and w.status != OpStatusV11.FAIL:
            groups.setdefault(w.gid, []).append(w)
            wid_to_gid[w.wid] = w.gid

    multi_op_gids = {g for g, ops in groups.items() if len(ops) >= 2}
    if not multi_op_gids:
        return False

    g_vid = wid_to_gid.get(vid)
    g_mid = wid_to_gid.get(mid)
    if g_vid in multi_op_gids and g_mid != g_vid:
        return True
    if g_mid in multi_op_gids and g_vid != g_mid:
        return True
    return False


class SevenGateChecker:
    """Bộ Kiểm tra 7 Cổng (Cổng 0 -> Cổng 6) dùng Reference Model A (đã qua Gate G2) + P8."""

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
        out_a_path: Path | None = None,
    ) -> tuple[list[VerdictRecord], list[HistoryVerdictRecord], dict[str, Any]]:
        """Chấm trọn bộ 3 file Pha 1 qua Reference Model A + đủ 7 Cổng (GET & SEARCH) + kiểm P8 toàn lịch sử.

        Nếu `out_a_path` được truyền vào, đáp án chuẩn của Reference Model A sẽ được ghi ra tệp `out_a.jsonl`.
        """
        start_t = time.monotonic()
        contract_id = str(contract["contract_id"])
        semantics = str(contract["semantics"])
        tau = float(contract.get("tau", TAU_TIE))
        tau_score = float(contract.get("tau_score", TAU_SCORE))
        profile = self.registry.get_profile(contract_id)
        system = str(profile.get("system", "postgresql+pgvector"))

        ordered = sorted(records, key=lambda r: r.op_id)
        writes = [r for r in ordered if r.type in WRITE_OP_TYPES]
        writes_by_key: dict[int, list[HistoryRecord]] = {}
        wids_by_key: dict[int, list[int]] = {}
        for w in writes:
            if w.key is not None:
                writes_by_key.setdefault(w.key, []).append(w)
                if w.wid is not None:
                    wids_by_key.setdefault(w.key, []).append(w.wid)

        # Pha 2a: Chạy Reference Model A (đã qua Gate G2) và lưu out_a.jsonl (nếu có out_a_path)
        ref_bundle = _build_refmodel_bundle(ordered, values, contract)
        ref_rows = evaluate_bundle(ref_bundle, budget=self.per_read_budget)
        if out_a_path is not None:
            write_output(ref_rows, out_a_path)
        ref_by_op: dict[int, dict[str, Any]] = {int(r["op_id"]): r for r in ref_rows}

        verdicts: list[VerdictRecord] = []
        budget_exhausted = False

        for rec in ordered:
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

            ref = ref_by_op.get(rec.op_id)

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

                # Gate 3 & 6: Đối chiếu với đáp án của Reference Model A (admissible / strict / reference)
                prov_p0 = self.registry.get_provenance("P0", contract_id)
                if ref is None or ref.get("status") == "UNKNOWN":
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P0,
                            verdict=VerdictLabelV11.UNKNOWN,
                            provenance=prov_p0,
                            reason_code="refmodel_budget",
                        )
                    )
                    continue
                if ref.get("status") == "HISTORY_INCONSISTENT":
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P0,
                            verdict=VerdictLabelV11.HISTORY_INCONSISTENT,
                            provenance=prov_p0,
                            reason_code="S_adm is empty",
                        )
                    )
                    continue

                adm = _parse_state_set(ref.get("admissible")) or set()
                strict_adm = _parse_state_set(ref.get("strict_admissible")) or set()
                ref_adm = _parse_state_set(ref.get("reference_admissible"))

                if not adm:
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P0,
                            verdict=VerdictLabelV11.HISTORY_INCONSISTENT,
                            provenance=prov_p0,
                            reason_code="S_adm is empty",
                        )
                    )
                    continue

                if obs_state not in adm:
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P0,
                            verdict=VerdictLabelV11(self.registry.violation_label_for("P0", contract_id)),
                            provenance=prov_p0,
                            reason_code="obs_not_in_S_adm",
                        )
                    )
                    continue

                permitted = (
                    semantics == ASYNC_ORDERED
                    and ref_adm is not None
                    and obs_state not in ref_adm
                )

                # Gate 6: P2-APP (nhóm 2 lệnh rời chung gid)
                writes_k = writes_by_key.get(rec.key, [])
                if _is_group_torn_state(obs_state, writes_k):
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P2_APP,
                            verdict=VerdictLabelV11.APP_INVARIANT,
                            provenance=self.registry.get_provenance("P2-APP", contract_id),
                            permitted_anomaly=permitted,
                            permitted_property=("P2-APP" if permitted else None),
                            reason_code="group_atomicity_torn_read",
                        )
                    )
                    continue

                verdicts.append(
                    VerdictRecord(
                        op_id=rec.op_id,
                        property=PropIDV11.P0,
                        verdict=(
                            VerdictLabelV11.PASS
                            if obs_state in strict_adm
                            else VerdictLabelV11.PASS_COND
                        ),
                        provenance=prov_p0,
                        permitted_anomaly=permitted,
                        permitted_property=("P0" if permitted else None),
                    )
                )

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

                # Gate 1: Well-formedness W1, W2, W4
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

                # Resolve query vector for W3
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

                # Gate 2 (P6) + W3 + Gate 3 (P3 soundness via refmodel_a per_key_admissible)
                p3_viol = False
                p6_viol = False
                w3_viol = False
                search_permitted = False
                vec_map = values.get("vectors", {})

                per_key_adm: dict[str, Any] = (
                    (ref.get("per_key_admissible") or {}) if ref and ref.get("status") == "OK" else {}
                )
                ref_poss_elig = (
                    set(int(x) for x in ref["reference_poss_elig"])
                    if ref and ref.get("reference_poss_elig") is not None
                    else None
                )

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
                        # Check admissibility under contract using refmodel_a
                        raw_adm_k = per_key_adm.get(str(kid))
                        if raw_adm_k is not None:
                            adm_k = _parse_state_set(raw_adm_k) or set()
                            if obs_st not in adm_k:
                                p3_viol = True
                                break
                            # QA-007: permitted_anomaly for SEARCH under async_ordered
                            if (
                                semantics == ASYNC_ORDERED
                                and ref_poss_elig is not None
                                and kid not in ref_poss_elig
                            ):
                                search_permitted = True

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

                # Gate 4: Completeness P4 (must_in & n_min từ Reference Model A)
                if ref is None or ref.get("status") == "UNKNOWN":
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P4,
                            verdict=VerdictLabelV11.UNKNOWN,
                            provenance=self.registry.get_provenance("P4", contract_id),
                            reason_code="p4_budget_exceeded",
                        )
                    )
                elif ref.get("status") == "HISTORY_INCONSISTENT":
                    verdicts.append(
                        VerdictRecord(
                            op_id=rec.op_id,
                            property=PropIDV11.P4,
                            verdict=VerdictLabelV11.HISTORY_INCONSISTENT,
                            provenance=self.registry.get_provenance("P4", contract_id),
                            reason_code="S_adm is empty",
                        )
                    )
                else:
                    must_in = {int(x) for x in (ref.get("must_in") or [])}
                    n_min = int(ref.get("n_min") or 0)
                    missing = must_in - set(ret_ids)
                    shortfall = len(ret_ids) < n_min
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
            if semantics != SYNC_LINEARIZABLE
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


def _discover_bundles(root: Path) -> list[Path]:
    """Tìm tất cả thư mục chứa `history.jsonl` dưới `root`."""
    if (root / "history.jsonl").is_file():
        return [root]
    return sorted(p.parent for p in root.rglob("history.jsonl"))


def main(argv: list[str] | None = None) -> int:
    """CLI Pha 2 Offline: chấm lại toàn bộ các bundle đã ghi bằng Reference Model A + Checker 7 Cổng."""
    parser = argparse.ArgumentParser(
        description="Offline Phase 2 Checker (Reference Model A + 7 Gates + P8)."
    )
    parser.add_argument(
        "--bundles",
        required=True,
        type=Path,
        help="Bundle directory or parent directory containing run folders (e.g. runs/smoke).",
    )
    parser.add_argument("--budget", type=int, default=100_000, help="Per-read budget for refmodel_a.")
    args = parser.parse_args(argv)

    bundles = _discover_bundles(args.bundles)
    if not bundles:
        print(f"[ERROR] No bundles (history.jsonl) found under {args.bundles}")
        return 2

    checker = SevenGateChecker(per_read_budget=args.budget)
    rows: list[dict[str, Any]] = []

    for idx, bdir in enumerate(bundles, start=1):
        records, values, contract = load_bundle(bdir)
        out_a_path = bdir / "out_a.jsonl"
        verdicts, hist_verdicts, summary = checker.check_bundle(
            records, values, contract, out_a_path=out_a_path
        )

        with (bdir / "verdicts.jsonl").open("w", encoding="utf-8") as fh:
            for v in verdicts:
                fh.write(v.model_dump_json() + "\n")
        with (bdir / "history_verdicts.jsonl").open("w", encoding="utf-8") as fh:
            for hv in hist_verdicts:
                fh.write(hv.model_dump_json() + "\n")

        # Giữ lại các trường metadata chiến dịch (nếu summary.json cũ đã có)
        summary_path = bdir / "summary.json"
        if summary_path.is_file():
            old = json.loads(summary_path.read_text(encoding="utf-8"))
            for k_keep in (
                "run_name", "scenario", "seed", "system", "isolation",
                "b1_violations", "b2_violations", "b3_violations", "b4_violations", "mean_recall_at_k",
            ):
                if k_keep in old:
                    summary[k_keep] = old[k_keep]
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        verdict_str = "; ".join(f"{k}={v}" for k, v in sorted(summary["verdict_counts"].items()))
        rows.append(
            {
                "run_name": summary.get("run_name", bdir.name),
                "scenario": summary.get("scenario", ""),
                "seed": summary.get("seed", ""),
                "system": summary.get("system", ""),
                "contract": summary["contract_id"],
                "isolation": summary.get("isolation", ""),
                "records": summary["records"],
                "violations": summary["violations"],
                "permitted_anomalies": summary["permitted_anomalies"],
                "P8": summary["p8"],
                "verdicts": verdict_str,
            }
        )
        print(
            f"[{idx:02d}/{len(bundles):02d}] {bdir.name:30s} violations={summary['violations']:2d} "
            f"P8={summary['p8']:4s} out_a=OK ({verdict_str})"
        )

    if args.bundles.is_dir() and len(bundles) > 1:
        csv_path = args.bundles / "run_verdict_table.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"\n[DONE] Updated {len(rows)} bundles (out_a.jsonl + verdicts) & {csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
