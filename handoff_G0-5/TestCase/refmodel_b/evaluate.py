"""Đánh giá GET và SEARCH bằng bộ giải Model B, rồi tạo các bản ghi kết quả."""
from __future__ import annotations

import base64
import math
import struct
from typing import Any, Optional

from .io_utils import (
    READ_GET_TYPES, READ_SEARCH_TYPES, WRITE_TYPES, Bundle, Op, State, sort_states,
)
from .solver import compute_admissible


QDRANT_EPS_DEC = 1e-4
VEC_WRITE_TYPES: frozenset[str] = frozenset({"UPSERT", "INSERT", "UPDATE_VECTOR"})


def eval_filter(ast: Optional[dict[str, Any]], meta: dict[str, Any]) -> bool:
    """Kiểm tra metadata theo cây biểu thức bộ lọc. Tên toán tử có thể viết hoa hoặc thường."""
    if ast is None:
        return True

    op = str(ast["op"]).lower()
    if op == "eq":
        return meta.get(ast["field"]) == ast["value"]
    if op == "in":
        return meta.get(ast["field"]) in ast["values"]
    if op == "between":
        val = meta.get(ast["field"])
        if val is None:
            return False
        return ast["lo"] <= val <= ast["hi"]
    if op == "and":
        return all(eval_filter(arg, meta) for arg in ast["args"])
    if op == "or":
        return any(eval_filter(arg, meta) for arg in ast["args"])
    if op == "not":
        return not eval_filter(ast["arg"], meta)

    raise ValueError(f"Unsupported filter operator: {ast['op']!r}")


def cosine_dist(q: list[float], v: list[float]) -> float:
    """Tính khoảng cách cosine 1 - (q·v)/(||q||·||v||)."""
    dot = 0.0
    nq2 = 0.0
    nv2 = 0.0
    for a, b in zip(q, v):
        fa = float(a)
        fb = float(b)
        dot += fa * fb
        nq2 += fa * fa
        nv2 += fb * fb
    if nq2 == 0.0 or nv2 == 0.0:
        return 1.0
    return 1.0 - (dot / (math.sqrt(nq2) * math.sqrt(nv2)))


def _l2_distance(a: tuple[float, ...] | list[float], b: list[float]) -> float:
    """Tính khoảng cách Euclid để đối chiếu vector do Qdrant trả về."""
    acc = 0.0
    for x, y in zip(a, b):
        d = float(x) - float(y)
        acc += d * d
    return math.sqrt(acc)


def _decode_vec_bytes_and_floats(
    outputs: dict[str, Any], dim: int
) -> tuple[Optional[bytes], Optional[tuple[float, ...]]]:
    """Đọc vector thành cả byte gốc lẫn dãy số float32."""
    if outputs.get("vec_b64") is not None:
        raw = base64.b64decode(outputs["vec_b64"])
        if len(raw) != dim * 4:
            return None, None
        vals = struct.unpack(f"<{dim}f", raw)
        return raw, vals
    if outputs.get("vec") is not None:
        vec_list = [float(x) for x in outputs["vec"]]
        if len(vec_list) != dim:
            return None, None
        raw = struct.pack(f"<{dim}f", *vec_list)
        vals = struct.unpack(f"<{dim}f", raw)
        return raw, vals
    return None, None


def decode_vec_wid(
    outputs: dict[str, Any],
    key: int,
    read_op: Op,
    bundle: Bundle,
    key_writes: list[Op],
) -> Optional[int]:
    """Tìm phiên bản duy nhất khớp vector quan sát. Trả None nếu không khớp hoặc khớp nhiều phiên bản."""
    raw_bytes, obs_vals = _decode_vec_bytes_and_floats(outputs, bundle.dim)
    if raw_bytes is None or obs_vals is None:
        return None

    
    #  Xét ghi vector bắt đầu trước khi GET trả về.
    # Gộp các lần thử lại theo wid.
    candidate_wids: set[int] = set()
    for w in key_writes:
        if (
            w.op_type in VEC_WRITE_TYPES
            and w.status != "FAIL"
            and w.wid is not None
            and w.inv_ns < read_op.resp_ns
        ):
            candidate_wids.add(w.wid)

    matches: list[int] = []
    if bundle.contract.is_pg:
        for wid in sorted(candidate_wids):
            vec_w = bundle.vectors.get(wid)
            if vec_w is None or len(vec_w) != bundle.dim:
                continue
            cand_bytes = struct.pack(f"<{bundle.dim}f", *vec_w)
            if cand_bytes == raw_bytes:
                matches.append(wid)
    else:
        for wid in sorted(candidate_wids):
            vec_w = bundle.vectors.get(wid)
            if vec_w is None or len(vec_w) != bundle.dim:
                continue
            if _l2_distance(obs_vals, vec_w) <= QDRANT_EPS_DEC:
                matches.append(wid)

    if len(matches) == 1:
        return matches[0]
    return None


def decode_get_observation(
    read_op: Op, bundle: Bundle, key_writes: list[Op]
) -> tuple[bool, State]:
    """Trả (True, None) nếu khóa vắng mặt, (True, (vid, mid)) nếu giải mã được, hoặc (False, None) nếu quan sát không xác định được."""
    if read_op.status != "OK" or not isinstance(read_op.outputs, dict):
        return False, None

    found = read_op.outputs.get("found")
    if found is False:
        return True, None
    if found is not True or read_op.key is None:
        return False, None

    payload = read_op.outputs.get("payload")
    if not isinstance(payload, dict) or payload.get("m_wid") is None:
        return False, None
    mid = int(payload["m_wid"])

    # Kiểm tra mid thuộc một ghi metadata bắt đầu trước lúc GET trả về.
    valid_mids = {
        w.wid
        for w in key_writes
        if w.op_type in {"UPSERT", "INSERT", "UPDATE_META"}
        and w.status != "FAIL"
        and w.wid is not None
        and w.inv_ns < read_op.resp_ns
    }
    if mid not in valid_mids:
        return False, None

    # Dùng vid có sẵn hoặc đối chiếu vector để tìm phiên bản.
    if read_op.outputs.get("vid") is not None:
        vid = int(read_op.outputs["vid"])
    else:
        vid = decode_vec_wid(read_op.outputs, read_op.key, read_op, bundle, key_writes)
        if vid is None:
            return False, None

    return True, (vid, mid)


def _extract_search_output_keys(read_op: Op) -> set[int]:
    """Lấy ID các khóa có trong kết quả SEARCH, SEARCH_ID hoặc GET_DUAL."""
    out = read_op.outputs
    items: list[Any] = []
    if isinstance(out, list):
        items = out
    elif isinstance(out, dict):
        if isinstance(out.get("search"), list):
            items = out["search"]
        elif isinstance(out.get("results"), list):
            items = out["results"]
    keys: set[int] = set()
    for item in items:
        if isinstance(item, dict) and item.get("id") is not None:
            keys.add(int(item["id"]))
    return keys


def _resolve_query_vector(read_op: Op, bundle: Bundle) -> list[float]:
    """Tìm vector truy vấn qua query_seq hoặc dùng vector đã ghi theo query_wid."""
    inputs = read_op.inputs or {}
    if inputs.get("query_seq") is not None:
        qseq = int(inputs["query_seq"])
        return bundle.queries[qseq]
    if inputs.get("query_wid") is not None:
        qwid = int(inputs["query_wid"])
        return bundle.vectors[qwid]
    raise ValueError(
        f"SEARCH op_id={read_op.op_id} missing both inputs.query_seq and inputs.query_wid"
    )


def _resolve_meta(mid: int, bundle: Bundle, write_meta_by_wid: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Tra metadata theo mid, ưu tiên values.json rồi đến metadata trong lịch sử ghi."""
    if mid in bundle.meta:
        return bundle.meta[mid]
    if mid in write_meta_by_wid:
        return write_meta_by_wid[mid]
    raise KeyError(f"Metadata for m_wid={mid} not found in values.json or history")


def evaluate_get(
    q_op: Op,
    bundle: Bundle,
    k_writes: list[Op],
    prior_forced_by_key: dict[int, list[tuple[int, set[int]]]],
    prior_forced_strict_by_key: dict[int, list[tuple[int, set[int]]]],
    budget: int,
    is_requested: bool,
) -> dict[str, Any] | None:
    """Tính tập trạng thái GET hợp lệ, so với quan sát và lưu bằng chứng cho các phép đọc sau."""
    semantics = bundle.contract.semantics
    assert q_op.key is not None
    k = q_op.key

    # Thu bằng chứng từ GET cùng khóa đã hoàn tất trước khi GET này bắt đầu.
    must_read: set[int] = set()
    must_read_strict: set[int] = set()
    if semantics == "sync_linearizable":
        for r_resp, f_ids in prior_forced_by_key.get(k, []):
            if r_resp < q_op.inv_ns:
                must_read |= f_ids
        for r_resp, f_ids in prior_forced_strict_by_key.get(k, []):
            if r_resp < q_op.inv_ns:
                must_read_strict |= f_ids

    # Kết quả chính, strict và tham chiếu dùng chung ngân sách của GET.
    main_res = compute_admissible(q_op, k_writes, semantics, must_read, budget)
    budget_used = main_res.budget_used
    status = main_res.status
    strict_res = None
    ref_res = None
    needs_reference = semantics == "async_ordered" or any(
        write.status == "ACK" for write in k_writes
    )

    if status != "UNKNOWN":
        # Tính lại trạng thái khi coi các lần ghi INDET không có hiệu lực.
        strict_res = compute_admissible(
            q_op, k_writes, semantics, must_read_strict,
            budget - budget_used, exclude_indet=True,
        )
        budget_used += strict_res.budget_used
        if strict_res.status == "UNKNOWN":
            status = "UNKNOWN"

    if status != "UNKNOWN" and needs_reference:
        ref_res = compute_admissible(
            q_op, k_writes, "sync_linearizable", must_read,
            budget - budget_used, treat_ack_as_ok=True,
        )
        budget_used += ref_res.budget_used
        if ref_res.status == "UNKNOWN":
            status = "UNKNOWN"

    # Chỉ truyền bằng chứng khi quan sát nằm trong tập trạng thái hợp lệ chính.
    forced_writes = None
    if status == "OK":
        obs_valid, obs_state = decode_get_observation(q_op, bundle, k_writes)
        if obs_valid and obs_state in main_res.states:
            forced = main_res.forced_writes_by_state[obs_state]
            forced_writes = sorted(forced)
            if semantics == "sync_linearizable":
                if forced:
                    prior_forced_by_key.setdefault(k, []).append((q_op.resp_ns, forced))
                if strict_res is not None:
                    strict_forced = strict_res.forced_writes_by_state.get(obs_state)
                    if strict_forced:
                        prior_forced_strict_by_key.setdefault(k, []).append(
                            (q_op.resp_ns, strict_forced)
                        )

    if not is_requested:
        return None

    return {
        "op_id": q_op.op_id,
        "kind": "GET",
        "key": k,
        "status": status,
        "admissible": sort_states(main_res.states) if status == "OK" else [],
        "strict_admissible": (
            sort_states(strict_res.states)
            if status != "UNKNOWN" and strict_res is not None else []
        ),
        "reference_admissible": (
            (sort_states(ref_res.states) if status != "UNKNOWN" and ref_res else [])
            if needs_reference else None
        ),
        "forced_writes": forced_writes,
        "budget_used": budget_used,
    }

def evaluate_search(
    q_op: Op,
    bundle: Bundle,
    writes_by_key: dict[int, list[Op]],
    write_meta_by_wid: dict[int, dict[str, Any]],
    prior_forced_by_key: dict[int, list[tuple[int, set[int]]]],
    budget: int,
) -> dict[str, Any]:
    """Xác định khóa có thể thỏa lọc, khóa chắc chắn thỏa lọc và khóa chắc chắn thuộc top-K."""
    semantics = bundle.contract.semantics
    tau = bundle.contract.tau
    inputs = q_op.inputs or {}
    k_limit = int(inputs.get("k", 1))
    flt = inputs.get("filter")
    id_filter = inputs.get("id_filter")
    if id_filter is None and q_op.op_type in ("SEARCH_ID", "GET_DUAL"):
        id_filter = q_op.key
    if id_filter is not None:
        id_filter = int(id_filter)

    q_vec = _resolve_query_vector(q_op, bundle)
    output_keys = _extract_search_output_keys(q_op)

    # Xét khóa từ lịch sử ghi và khóa xuất hiện trong kết quả SEARCH.
    if id_filter is not None:
        candidate_keys = sorted({id_filter} | output_keys)
    else:
        candidate_keys = sorted(set(writes_by_key.keys()) | output_keys)

    total_budget_used = 0
    overall_status = "OK"
    per_key_states: dict[int, set[State]] = {}

    for y in candidate_keys:
        k_writes = writes_by_key.get(y, [])
        # Nếu chưa có ghi nào có thể hiệu lực, trạng thái duy nhất là khóa vắng mặt.
        if not any(
            w.status != "FAIL" and w.inv_ns < q_op.resp_ns for w in k_writes
        ):
            per_key_states[y] = {None}
            continue

        must_read_y: set[int] = set()
        if semantics == "sync_linearizable":
            for r_resp, f_ids in prior_forced_by_key.get(y, []):
                if r_resp < q_op.inv_ns:
                    must_read_y |= f_ids

        remaining = budget - total_budget_used
        if remaining <= 0:
            overall_status = "UNKNOWN"
            break

        res_y = compute_admissible(
            q_op,
            k_writes,
            semantics,
            must_read_y,
            remaining,
        )
        total_budget_used += res_y.budget_used

        if res_y.status == "UNKNOWN":
            overall_status = "UNKNOWN"
            break
        if res_y.status == "HISTORY_INCONSISTENT":
            overall_status = "HISTORY_INCONSISTENT"
            break
        per_key_states[y] = res_y.states

    if overall_status != "OK":
        return {
            "op_id": q_op.op_id,
            "kind": "SEARCH",
            "status": overall_status,
            "poss_elig": [],
            "def_elig": [],
            "must_in": [],
            "n_min": 0,
            "d_min": {},
            "d_max": {},
            "per_key_admissible": {},
            "budget_used": min(total_budget_used, budget),
        }

    # poss_elig là thỏa lọc ở ít nhất một trạng thái; def_elig là thỏa ở mọi trạng thái.
    poss_elig: list[int] = []
    def_elig: list[int] = []
    d_min: dict[str, float] = {}
    d_max: dict[str, float] = {}

    for y in candidate_keys:
        states_y = per_key_states[y]
        elig_dists: list[float] = []
        all_elig = len(states_y) > 0

        for st in states_y:
            if st is None:
                all_elig = False
                continue
            if id_filter is not None and y != id_filter:
                all_elig = False
                continue
            vid, mid = st
            meta_m = _resolve_meta(mid, bundle, write_meta_by_wid)
            if eval_filter(flt, meta_m):
                dist = cosine_dist(q_vec, bundle.vectors[vid])
                elig_dists.append(dist)
            else:
                all_elig = False

        if elig_dists:
            poss_elig.append(y)
            d_min[str(y)] = min(elig_dists)
        if all_elig and elig_dists:
            def_elig.append(y)
            d_max[str(y)] = max(elig_dists)

    # Khóa chắc chắn thuộc top-K nếu có dưới K đối thủ có thể xếp trước hoặc hòa với nó.
    must_in: list[int] = []
    for y in def_elig:
        dy_max = d_max[str(y)]
        competitors = sum(
            1
            for z in poss_elig
            if z != y and d_min[str(z)] <= dy_max + tau
        )
        if competitors < k_limit:
            must_in.append(y)

    n_min = min(k_limit, len(def_elig))

    # Báo tập trạng thái cho cả khóa được trả về và khóa có thể thỏa lọc.
    reported_keys = sorted(output_keys | set(poss_elig))
    per_key_admissible = {
        str(y): sort_states(per_key_states[y]) for y in reported_keys
    }

    return {
        "op_id": q_op.op_id,
        "kind": "SEARCH",
        "status": "OK",
        "poss_elig": poss_elig,
        "def_elig": def_elig,
        "must_in": must_in,
        "n_min": n_min,
        "d_min": d_min,
        "d_max": d_max,
        "per_key_admissible": per_key_admissible,
        "budget_used": total_budget_used,
    }

def evaluate_bundle(
    bundle: Bundle,
    *,
    budget: int = 1_000_000,
    op_ids: Optional[set[int]] = None,
) -> list[dict[str, Any]]:
    """Xử lý theo thời điểm hoàn tất để truyền bằng chứng từ GET trước, rồi trả kết quả theo op_id."""
    semantics = bundle.contract.semantics

    # Gom các ghi theo khóa và giữ metadata trong lịch sử để tra khi cần.
    writes_by_key: dict[int, list[Op]] = {}
    write_meta_by_wid: dict[int, dict[str, Any]] = {}
    for op in bundle.ops:
        if op.op_type in WRITE_TYPES and op.key is not None:
            writes_by_key.setdefault(op.key, []).append(op)
            if op.wid is not None and isinstance(op.inputs.get("meta"), dict):
                write_meta_by_wid.setdefault(op.wid, op.inputs["meta"])

    for kw in writes_by_key.values():
        kw.sort(key=lambda w: w.op_id)

    # Lấy các phép đọc mà Model B hỗ trợ.
    read_ops = [
        op
        for op in bundle.ops
        if op.op_type in READ_GET_TYPES or op.op_type in READ_SEARCH_TYPES
    ]

    # Xử lý theo thời điểm hoàn tất để GET trước kịp cung cấp bằng chứng cho GET sau.
    read_ops_chrono = sorted(read_ops, key=lambda o: (o.resp_ns, o.op_id))

    # Lưu thời điểm GET trả về và các ghi mà quan sát của GET xác nhận.
    prior_forced_by_key: dict[int, list[tuple[int, set[int]]]] = {}
    prior_forced_strict_by_key: dict[int, list[tuple[int, set[int]]]] = {}

    results_by_op_id: dict[int, dict[str, Any]] = {}

    # Chọn ID phép đọc cần xuất khi CLI nhận --op-ids.
    requested_reads = (
        {op.op_id for op in read_ops if op.op_id in op_ids}
        if op_ids is not None
        else {op.op_id for op in read_ops}
    )

    for q_op in read_ops_chrono:
        is_requested = q_op.op_id in requested_reads

        # Chỉ giữ GET đồng bộ ngoài danh sách xuất vì chúng có thể cung cấp bằng chứng.
        if not is_requested:
            if semantics != "sync_linearizable" or q_op.op_type not in READ_GET_TYPES:
                continue

        if q_op.op_type in READ_GET_TYPES:
            assert q_op.key is not None
            result = evaluate_get(
                q_op, bundle, writes_by_key.get(q_op.key, []),
                prior_forced_by_key, prior_forced_strict_by_key, budget, is_requested,
            )
        else:
            result = evaluate_search(
                q_op, bundle, writes_by_key, write_meta_by_wid, prior_forced_by_key, budget,
            )
        if result is not None:
            results_by_op_id[q_op.op_id] = result

    # Xuất theo op_id để dễ đối chiếu hai model.
    return [results_by_op_id[oid] for oid in sorted(results_by_op_id)]
