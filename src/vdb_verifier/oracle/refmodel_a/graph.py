"""Step 2 & 3: State transitions, edge relations (=>_f, ->_o), Must/May sets, and barrier cuts."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

from .io_utils import Operation

State = tuple[int, int] | None  # None represents bottom (absent key)

_INF_NS = 1 << 62


@dataclass(frozen=True, slots=True)
class EdgeGraph:
    """Bitmask representation of a write layer's =>_f / ->_o edges and closed Must mask."""

    ops: tuple[Operation, ...]
    must_mask: int
    ord_pred: tuple[int, ...]
    force_pred: tuple[int, ...]
    force_desc: tuple[int, ...]  # reflexive transitive closure of =>_f descendants


@dataclass(frozen=True, slots=True)
class MustMaySet:
    """Prepared active May writes and Must op_ids for one read window."""

    consistent: bool
    active_may: tuple[Operation, ...]
    must_op_ids: set[int]
    is_exact_prefix: bool


def apply_write(op: Operation, state: State) -> tuple[bool, State]:
    """Apply a write op to `state`, enforcing PG rowcount preconditions (specs/01 §2)."""
    t = op.op_type
    rc = op.rowcount

    if t == "UPSERT":
        assert op.wid is not None
        return True, (op.wid, op.wid)

    if t == "INSERT":
        assert op.wid is not None
        if rc == 1:
            return (False, state) if state is not None else (True, (op.wid, op.wid))
        if rc == 0:
            return (False, state) if state is None else (True, state)
        return True, ((op.wid, op.wid) if state is None else state)

    if t == "UPDATE_VECTOR":
        assert op.wid is not None
        if rc == 1:
            return (False, state) if state is None else (True, (op.wid, state[1]))
        if rc == 0:
            return (False, state) if state is not None else (True, None)
        return True, ((op.wid, state[1]) if state is not None else None)

    if t == "UPDATE_META":
        assert op.wid is not None
        if rc == 1:
            return (False, state) if state is None else (True, (state[0], op.wid))
        if rc == 0:
            return (False, state) if state is not None else (True, None)
        return True, ((state[0], op.wid) if state is not None else None)

    if t == "DELETE":
        if rc == 1:
            return (False, state) if state is None else (True, None)
        if rc == 0:
            return (False, state) if state is not None else (True, None)
        return True, None

    raise ValueError(f"Not a write operation type: {t!r}")


def effective_status(op: Operation, *, ack_as_ok: bool) -> str:
    if ack_as_ok and op.status == "ACK":
        return "OK"
    return op.status


def has_forcing_edge(
    w1: Operation,
    w2: Operation,
    *,
    wal_ordered: bool,
    ack_as_ok: bool,
) -> bool:
    """Forcing edge w1 =>_f w2 per specs/01 §4."""
    s1 = effective_status(w1, ack_as_ok=ack_as_ok)
    if s1 == "OK" and w1.resp_ns < w2.inv_ns:
        return True
    if (
        wal_ordered
        and s1 in ("OK", "ACK")
        and w1.opid is not None
        and w2.opid is not None
        and w1.shard == w2.shard
        and w1.collection == w2.collection
        and w1.opid < w2.opid
    ):
        return True
    return False


def has_ordering_edge(
    w1: Operation,
    w2: Operation,
    *,
    wal_ordered: bool,
    ack_as_ok: bool,
) -> bool:
    """Ordering edge w1 ->_o w2 per specs/01 §4."""
    if has_forcing_edge(w1, w2, wal_ordered=wal_ordered, ack_as_ok=ack_as_ok):
        return True
    s1 = effective_status(w1, ack_as_ok=ack_as_ok)
    if s1 == "INDET" and w1.settle_ns is not None and w1.settle_ns < w2.inv_ns:
        return True
    return False


def _end_time_ns(op: Operation, *, ack_as_ok: bool) -> int:
    s = effective_status(op, ack_as_ok=ack_as_ok)
    if s == "OK":
        return op.resp_ns
    if s == "INDET" and op.settle_ns is not None:
        return op.settle_ns
    return _INF_NS


def build_edges(
    ops: tuple[Operation, ...],
    must_op_ids: set[int],
    *,
    wal_ordered: bool,
    ack_as_ok: bool,
) -> EdgeGraph | None:
    """Build =>_f and ->_o bitmask graphs for `ops`; return None if Must is cyclic."""
    n = len(ops)
    force_pred = [0] * n
    force_succ = [0] * n
    ord_pred = [0] * n

    for i in range(n):
        wi = ops[i]
        bit_i = 1 << i
        for j in range(n):
            if i == j:
                continue
            wj = ops[j]
            if has_forcing_edge(wi, wj, wal_ordered=wal_ordered, ack_as_ok=ack_as_ok):
                force_pred[j] |= bit_i
                force_succ[i] |= 1 << j
                ord_pred[j] |= bit_i
            elif has_ordering_edge(wi, wj, wal_ordered=wal_ordered, ack_as_ok=ack_as_ok):
                ord_pred[j] |= bit_i

    # Reflexive transitive closure of =>_f descendants
    force_desc = [1 << i for i in range(n)]
    for i in range(n):
        stack = force_succ[i]
        visited = 1 << i
        while stack:
            lsb = stack & -stack
            idx = lsb.bit_length() - 1
            stack ^= lsb
            if visited & lsb:
                continue
            visited |= lsb
            stack |= force_succ[idx] & ~visited
        force_desc[i] = visited

    must_mask = 0
    for i, op in enumerate(ops):
        if op.op_id in must_op_ids:
            must_mask |= 1 << i

    # Close must_mask downward under =>_f
    changed = True
    while changed:
        changed = False
        m = must_mask
        while m:
            lsb = m & -m
            idx = lsb.bit_length() - 1
            m ^= lsb
            add = force_pred[idx] & ~must_mask
            if add:
                must_mask |= add
                changed = True

    # Verify ->_o restricted to must_mask is acyclic
    rem_must = must_mask
    while rem_must:
        progressed = False
        scan = rem_must
        while scan:
            lsb = scan & -scan
            idx = lsb.bit_length() - 1
            scan ^= lsb
            if (ord_pred[idx] & rem_must) == 0:
                rem_must ^= lsb
                progressed = True
        if not progressed:
            return None

    return EdgeGraph(
        ops=ops,
        must_mask=must_mask,
        ord_pred=tuple(ord_pred),
        force_pred=tuple(force_pred),
        force_desc=tuple(force_desc),
    )


def compute_must_may(
    writes_sorted: tuple[Operation, ...],
    inv_times: tuple[int, ...],
    inv_ns: int,
    resp_ns: int,
    must_read_op_ids: set[int],
    *,
    wal_ordered: bool,
    ack_as_ok: bool,
) -> MustMaySet:
    """Compute Must(Q, k) and May(Q, k), filtering out writes forced by W_k \\ May (specs/01 §5)."""
    may_end = bisect_left(inv_times, resp_ns)
    may_writes = writes_sorted[:may_end]
    outside_writes = writes_sorted[may_end:]

    must_op_ids: set[int] = set()
    may_ids: set[int] = set()
    for w in may_writes:
        may_ids.add(w.op_id)
        if effective_status(w, ack_as_ok=ack_as_ok) == "OK" and w.resp_ns < inv_ns:
            must_op_ids.add(w.op_id)

    for wid_op in must_read_op_ids:
        if wid_op in may_ids:
            must_op_ids.add(wid_op)
        elif any(w.op_id == wid_op for w in outside_writes):
            return MustMaySet(False, (), set(), False)

    if not wal_ordered or not outside_writes or not may_writes:
        return MustMaySet(True, may_writes, must_op_ids, True)

    min_out_opid: dict[tuple[str | None, int | None], int] = {}
    for w in outside_writes:
        s = effective_status(w, ack_as_ok=ack_as_ok)
        if s in ("OK", "ACK") and w.opid is not None:
            sk = (w.collection, w.shard)
            prev = min_out_opid.get(sk)
            if prev is None or w.opid < prev:
                min_out_opid[sk] = w.opid

    if not min_out_opid:
        return MustMaySet(True, may_writes, must_op_ids, True)

    forbidden: set[int] = set()
    for w in may_writes:
        if w.opid is not None:
            min_o = min_out_opid.get((w.collection, w.shard))
            if min_o is not None and min_o < w.opid:
                forbidden.add(w.op_id)

    if not forbidden:
        return MustMaySet(True, may_writes, must_op_ids, True)

    changed = True
    while changed:
        changed = False
        for w1 in may_writes:
            if w1.op_id not in forbidden:
                continue
            for w2 in may_writes:
                if w2.op_id not in forbidden and has_forcing_edge(
                    w1, w2, wal_ordered=wal_ordered, ack_as_ok=ack_as_ok
                ):
                    forbidden.add(w2.op_id)
                    changed = True

    if forbidden & must_op_ids:
        return MustMaySet(False, (), set(), False)

    kept = tuple(w for w in may_writes if w.op_id not in forbidden)
    return MustMaySet(True, kept, must_op_ids, False)


def compute_barrier_cuts(
    writes_sorted: tuple[Operation, ...],
    must_op_ids: set[int],
    *,
    wal_ordered: bool,
    ack_as_ok: bool,
) -> list[int]:
    """Partition `writes_sorted` into exact barrier layers B_1..B_m."""
    n = len(writes_sorted)
    if n == 0:
        return []

    suffix_min_opid: list[dict[tuple[str | None, int | None], int]] | None = None
    if wal_ordered:
        suffix_min_opid = [{} for _ in range(n + 1)]
        cur: dict[tuple[str | None, int | None], int] = {}
        for i in range(n - 1, -1, -1):
            op = writes_sorted[i]
            if op.opid is not None:
                sk = (op.collection, op.shard)
                prev = cur.get(sk)
                if prev is None or op.opid < prev:
                    cur = dict(cur)
                    cur[sk] = op.opid
            suffix_min_opid[i] = cur

    cuts: list[int] = []
    max_end = -1
    has_optional_ok_in_prefix = False
    prefix_max_opid: dict[tuple[str | None, int | None], int] = {}

    for i in range(n - 1):
        op = writes_sorted[i]
        e = _end_time_ns(op, ack_as_ok=ack_as_ok)
        if e > max_end:
            max_end = e

        s = effective_status(op, ack_as_ok=ack_as_ok)
        if s == "OK" and op.op_id not in must_op_ids:
            has_optional_ok_in_prefix = True

        if wal_ordered and op.opid is not None:
            sk = (op.collection, op.shard)
            prev = prefix_max_opid.get(sk)
            if prev is None or op.opid > prev:
                prefix_max_opid[sk] = op.opid

        next_inv = writes_sorted[i + 1].inv_ns
        if max_end < next_inv and not has_optional_ok_in_prefix:
            reverse_opid = False
            if wal_ordered and suffix_min_opid is not None:
                r_mins = suffix_min_opid[i + 1]
                for sk, l_max in prefix_max_opid.items():
                    r_min = r_mins.get(sk)
                    if r_min is not None and r_min < l_max:
                        reverse_opid = True
                        break
            if not reverse_opid:
                cuts.append(i + 1)

    cuts.append(n)
    return cuts


def sort_states(states: set[State]) -> list[list[int] | None]:
    """Canonical ordering per specs/09 §3.1: null first, then ascending (vid, mid)."""
    out: list[list[int] | None] = []
    if None in states:
        out.append(None)
    for vid, mid in sorted(s for s in states if s is not None):
        out.append([vid, mid])
    return out
