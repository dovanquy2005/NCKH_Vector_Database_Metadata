"""Tính Must, May và các quan hệ thứ tự giữa thao tác ghi."""
from __future__ import annotations

from .io_utils import Op


def effective_status(w: Op, treat_ack_as_ok: bool) -> str:
    """Coi ACK như OK khi dựng kết quả tham chiếu đồng bộ."""
    if treat_ack_as_ok and w.status == "ACK":
        return "OK"
    return w.status


def force_edge(
    w1: Op, w2: Op, semantics: str, treat_ack_as_ok: bool = False
) -> bool:
    """w1 ⇒f w2: nếu w2 có hiệu lực, w1 phải có hiệu lực trước w2."""
    if w1.op_id == w2.op_id or w1.key != w2.key:
        return False
    s1 = effective_status(w1, treat_ack_as_ok)
    s2 = effective_status(w2, treat_ack_as_ok)
    if s1 == "FAIL" or s2 == "FAIL":
        return False

    # Ghi OK đã trả về trước khi ghi sau được gọi.
    if s1 == "OK" and w1.resp_ns < w2.inv_ns:
        return True

    # Trong async_ordered, so opid của các ghi cùng shard để biết thứ tự WAL.
    if (
        semantics == "async_ordered"
        and s1 in ("OK", "ACK")
        and w1.shard == w2.shard
        and w1.opid is not None
        and w2.opid is not None
        and w1.opid < w2.opid
    ):
        return True

    return False


def order_edge(
    w1: Op, w2: Op, semantics: str, treat_ack_as_ok: bool = False
) -> bool:
    """w1 →o w2: khi cả hai ghi có hiệu lực, w1 phải đứng trước w2."""
    if force_edge(w1, w2, semantics, treat_ack_as_ok):
        return True
    if w1.op_id == w2.op_id or w1.key != w2.key:
        return False
    s1 = effective_status(w1, treat_ack_as_ok)
    s2 = effective_status(w2, treat_ack_as_ok)
    if s1 == "FAIL" or s2 == "FAIL":
        return False

    # Ghi INDET đã ổn định tạo ràng buộc thứ tự khi cả hai ghi có hiệu lực.
    if s1 == "INDET" and w1.settle_ns is not None and w1.settle_ns < w2.inv_ns:
        return True

    return False


def compute_must_may(
    read_op: Op,
    key_writes: list[Op],
    must_read_ids: set[int],
    *,
    exclude_indet: bool,
    treat_ack_as_ok: bool,
) -> tuple[dict[int, Op], set[int], set[int]]:
    # Lấy ghi không FAIL. Khi tính strict_admissible, loại thêm INDET.
    """Must là các ghi bắt buộc có hiệu lực, May là các ghi có thể có hiệu lực trước khi phép đọc kết thúc."""
    w_k = [
        w
        for w in key_writes
        if w.status != "FAIL" and (not exclude_indet or w.status != "INDET")
    ]
    w_k.sort(key=lambda w: w.op_id)
    w_by_id = {w.op_id: w for w in w_k}

    # May gồm ghi đã bắt đầu trước lúc phép đọc trả về.
    may_ids = {w.op_id for w in w_k if w.inv_ns < read_op.resp_ns}

    # Must gồm ghi OK đã hoàn tất trước lúc đọc và ghi bị các GET trước buộc phải có.
    must_ids = {
        w.op_id
        for w in w_k
        if effective_status(w, treat_ack_as_ok) == "OK"
        and w.resp_ns < read_op.inv_ns
    }
    for wid_op in must_read_ids:
        if wid_op in w_by_id:
            must_ids.add(wid_op)

    return w_by_id, must_ids, may_ids


def build_edges(
    w_by_id: dict[int, Op],
    may_ids: set[int],
    semantics: str,
    treat_ack_as_ok: bool,
) -> tuple[dict[int, set[int]], dict[int, list[int]], dict[int, list[int]]]:
    """Lập bảng tiền nhiệm ⇒f và bảng tiền nhiệm, kế nhiệm →o cho bộ giải."""
    w_k = list(w_by_id.values())
    # Tìm tiền nhiệm ⇒f trên mọi ghi của khóa để phát hiện cả tiền nhiệm nằm ngoài May.
    force_preds: dict[int, set[int]] = {w.op_id: set() for w in w_k}
    for w2 in w_k:
        if w2.op_id not in may_ids:
            continue
        for w1 in w_k:
            if force_edge(w1, w2, semantics, treat_ack_as_ok):
                force_preds[w2.op_id].add(w1.op_id)

    # Lập các cạnh thứ tự →o giữa các ghi thuộc May.
    may_list = sorted(may_ids)
    order_succs: dict[int, list[int]] = {wid_op: [] for wid_op in may_list}
    order_preds: dict[int, list[int]] = {wid_op: [] for wid_op in may_list}
    for u in may_list:
        wu = w_by_id[u]
        for v in may_list:
            if u != v and order_edge(wu, w_by_id[v], semantics, treat_ack_as_ok):
                order_succs[u].append(v)
                order_preds[v].append(u)

    return force_preds, order_succs, order_preds
