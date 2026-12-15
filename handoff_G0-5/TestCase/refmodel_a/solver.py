"""Step 4: Model A admissible-state solver (barrier checkpoints + memoized iterative DFS)."""
from __future__ import annotations

from dataclasses import dataclass

from .graph import (
    EdgeGraph,
    State,
    apply_write,
    build_edges,
    compute_barrier_cuts,
    compute_must_may,
    effective_status,
    has_forcing_edge,
)
from .io_utils import Operation


@dataclass(frozen=True, slots=True)
class SolveResult:
    status: str  # "OK" | "UNKNOWN" | "HISTORY_INCONSISTENT"
    states: set[State]
    steps: int


def _solve_layer(
    graph: EdgeGraph,
    start_states: set[State],
    budget_left: int,
) -> SolveResult:
    """Compute exact reachable states after executing one barrier layer from `start_states`."""
    if not start_states:
        return SolveResult("HISTORY_INCONSISTENT", set(), 1)
    if budget_left <= 0:
        return SolveResult("UNKNOWN", set(), 0)

    ops = graph.ops
    n = len(ops)
    if n == 0:
        return SolveResult("OK", set(start_states), 1)

    must_mask = graph.must_mask

    # Fast path for singleton layer (common for settled sequential writes)
    if n == 1:
        op = ops[0]
        is_must = (must_mask & 1) != 0
        out_states: set[State] = set()
        steps = 0
        for s in start_states:
            steps += 1
            if steps > budget_left:
                return SolveResult("UNKNOWN", set(), steps)
            if not is_must:
                out_states.add(s)
            ok, nxt = apply_write(op, s)
            if ok:
                out_states.add(nxt)
        if not out_states:
            return SolveResult("HISTORY_INCONSISTENT", out_states, steps)
        return SolveResult("OK", out_states, steps)

    full_mask = (1 << n) - 1
    ord_pred = graph.ord_pred
    force_pred = graph.force_pred
    force_desc = graph.force_desc

    visited: set[tuple[State, int]] = set()
    stack: list[tuple[State, int]] = []
    for s in start_states:
        node = (s, full_mask)
        if node not in visited:
            visited.add(node)
            stack.append(node)

    out_states = set()
    steps = 0

    while stack:
        steps += 1
        if steps > budget_left:
            return SolveResult("UNKNOWN", set(), steps)
        cur_state, rem = stack.pop()
        if (rem & must_mask) == 0:
            out_states.add(cur_state)

        scan = rem
        while scan:
            lsb = scan & -scan
            v = lsb.bit_length() - 1
            scan ^= lsb

            if force_pred[v] & rem:
                continue

            blockers = ord_pred[v] & rem
            if blockers == 0:
                new_rem = rem ^ lsb
            else:
                drop = 0
                b = blockers
                while b:
                    blsb = b & -b
                    bidx = blsb.bit_length() - 1
                    b ^= blsb
                    drop |= force_desc[bidx]
                if (drop & must_mask) or (drop & lsb):
                    continue
                new_rem = (rem & ~drop) ^ lsb

            ok, nxt = apply_write(ops[v], cur_state)
            if not ok:
                continue
            nxt_node = (nxt, new_rem)
            if nxt_node not in visited:
                visited.add(nxt_node)
                stack.append(nxt_node)

    if not out_states:
        return SolveResult("HISTORY_INCONSISTENT", out_states, steps)
    return SolveResult("OK", out_states, steps)


def _solve_layer_with_witnesses(
    graph: EdgeGraph,
    start_states: set[State],
    budget_left: int,
) -> tuple[str, dict[State, tuple[State, tuple[int, ...]]], int]:
    """Like `_solve_layer`, recording one witness (prev_state, executed_op_ids) per reached state."""
    if not start_states:
        return "HISTORY_INCONSISTENT", {}, 1
    if budget_left <= 0:
        return "UNKNOWN", {}, 0

    ops = graph.ops
    n = len(ops)
    if n == 0:
        return "OK", {s: (s, ()) for s in start_states}, 1

    must_mask = graph.must_mask
    full_mask = (1 << n) - 1
    ord_pred = graph.ord_pred
    force_pred = graph.force_pred
    force_desc = graph.force_desc

    parent: dict[tuple[State, int], tuple[State, tuple[State, int] | None, int | None]] = {}
    stack: list[tuple[State, int]] = []
    for s in start_states:
        node = (s, full_mask)
        if node not in parent:
            parent[node] = (s, None, None)
            stack.append(node)

    reached_node: dict[State, tuple[State, int]] = {}
    steps = 0

    while stack:
        steps += 1
        if steps > budget_left:
            return "UNKNOWN", {}, steps
        cur_node = stack.pop()
        cur_state, rem = cur_node
        if (rem & must_mask) == 0 and cur_state not in reached_node:
            reached_node[cur_state] = cur_node

        scan = rem
        while scan:
            lsb = scan & -scan
            v = lsb.bit_length() - 1
            scan ^= lsb

            if force_pred[v] & rem:
                continue

            blockers = ord_pred[v] & rem
            if blockers == 0:
                new_rem = rem ^ lsb
            else:
                drop = 0
                b = blockers
                while b:
                    blsb = b & -b
                    bidx = blsb.bit_length() - 1
                    b ^= blsb
                    drop |= force_desc[bidx]
                if (drop & must_mask) or (drop & lsb):
                    continue
                new_rem = (rem & ~drop) ^ lsb

            ok, nxt = apply_write(ops[v], cur_state)
            if not ok:
                continue
            nxt_node = (nxt, new_rem)
            if nxt_node not in parent:
                parent[nxt_node] = (parent[cur_node][0], cur_node, v)
                stack.append(nxt_node)

    if not reached_node:
        return "HISTORY_INCONSISTENT", {}, steps

    witnesses: dict[State, tuple[State, tuple[int, ...]]] = {}
    for end_state, end_node in reached_node.items():
        exec_ids: list[int] = []
        node: tuple[State, int] | None = end_node
        origin = parent[end_node][0]
        while node is not None:
            _, prev_node, op_idx = parent[node]
            if op_idx is not None:
                exec_ids.append(ops[op_idx].op_id)
            node = prev_node
        exec_ids.reverse()
        witnesses[end_state] = (origin, tuple(exec_ids))
    return "OK", witnesses, steps


def _expand_forbidden(
    active_may: tuple[Operation, ...],
    forbidden_op_ids: set[int],
    *,
    wal_ordered: bool,
    ack_as_ok: bool,
) -> set[int]:
    forb = set(forbidden_op_ids)
    changed = True
    while changed:
        changed = False
        for w1 in active_may:
            if w1.op_id not in forb:
                continue
            for w2 in active_may:
                if w2.op_id not in forb and has_forcing_edge(
                    w1, w2, wal_ordered=wal_ordered, ack_as_ok=ack_as_ok
                ):
                    forb.add(w2.op_id)
                    changed = True
    return forb


class KeySolver:
    """Per-key incremental Model A solver with settled-prefix checkpoint caching."""

    def __init__(
        self,
        writes: list[Operation],
        *,
        wal_ordered: bool,
        ack_as_ok: bool,
        drop_indet: bool,
    ) -> None:
        self.wal_ordered = wal_ordered
        self.ack_as_ok = ack_as_ok
        self.drop_indet = drop_indet

        filtered = [
            w
            for w in writes
            if w.status != "FAIL" and (not drop_indet or w.status != "INDET")
        ]
        filtered.sort(key=lambda w: (w.inv_ns, w.resp_ns, w.op_id))
        self.writes: tuple[Operation, ...] = tuple(filtered)
        self.inv_times: tuple[int, ...] = tuple(w.inv_ns for w in self.writes)
        self._prefix_cache: dict[tuple[int, tuple[int, ...]], tuple[str, frozenset[State]]] = {}

    def _prefix_cache_key(
        self, prefix_end: int, active_may: tuple[Operation, ...], must_op_ids: set[int]
    ) -> tuple[int, tuple[int, ...]]:
        non_ok_forced = tuple(
            w.op_id
            for w in active_may[:prefix_end]
            if effective_status(w, ack_as_ok=self.ack_as_ok) != "OK" and w.op_id in must_op_ids
        )
        return (prefix_end, non_ok_forced)

    def compute_admissible(
        self,
        inv_ns: int,
        resp_ns: int,
        must_read_op_ids: set[int],
        budget_left: int,
        *,
        forbidden_op_ids: set[int] | None = None,
    ) -> SolveResult:
        if budget_left <= 0:
            return SolveResult("UNKNOWN", set(), 0)

        mm = compute_must_may(
            self.writes,
            self.inv_times,
            inv_ns,
            resp_ns,
            must_read_op_ids,
            wal_ordered=self.wal_ordered,
            ack_as_ok=self.ack_as_ok,
        )
        if not mm.consistent:
            return SolveResult("HISTORY_INCONSISTENT", set(), 1)

        active_may = mm.active_may
        must_op_ids = mm.must_op_ids
        is_exact_prefix = mm.is_exact_prefix

        if forbidden_op_ids:
            is_exact_prefix = False
            forb = _expand_forbidden(
                active_may,
                forbidden_op_ids,
                wal_ordered=self.wal_ordered,
                ack_as_ok=self.ack_as_ok,
            )
            if forb & must_op_ids:
                return SolveResult("HISTORY_INCONSISTENT", set(), 1)
            active_may = tuple(w for w in active_may if w.op_id not in forb)

        if not active_may:
            return SolveResult("OK", {None}, 1)

        cuts = compute_barrier_cuts(
            active_may,
            must_op_ids,
            wal_ordered=self.wal_ordered,
            ack_as_ok=self.ack_as_ok,
        )

        start_layer_idx = 0
        cur_states: set[State] = {None}
        total_steps = 0

        if is_exact_prefix and len(cuts) > 1:
            for li in range(len(cuts) - 2, -1, -1):
                c_end = cuts[li]
                ckey = self._prefix_cache_key(c_end, active_may, must_op_ids)
                cached = self._prefix_cache.get(ckey)
                if cached is not None:
                    c_status, c_states = cached
                    total_steps += 1
                    if total_steps > budget_left:
                        return SolveResult("UNKNOWN", set(), total_steps)
                    if c_status == "HISTORY_INCONSISTENT":
                        return SolveResult("HISTORY_INCONSISTENT", set(), total_steps)
                    cur_states = set(c_states)
                    start_layer_idx = li + 1
                    break

        prev_cut = 0 if start_layer_idx == 0 else cuts[start_layer_idx - 1]
        for li in range(start_layer_idx, len(cuts)):
            c_end = cuts[li]
            graph = build_edges(
                active_may[prev_cut:c_end],
                must_op_ids,
                wal_ordered=self.wal_ordered,
                ack_as_ok=self.ack_as_ok,
            )
            if graph is None:
                total_steps += 1
                if is_exact_prefix and li < len(cuts) - 1:
                    self._prefix_cache[self._prefix_cache_key(c_end, active_may, must_op_ids)] = (
                        "HISTORY_INCONSISTENT",
                        frozenset(),
                    )
                return SolveResult("HISTORY_INCONSISTENT", set(), total_steps)

            res = _solve_layer(graph, cur_states, budget_left - total_steps)
            total_steps += res.steps
            if res.status == "UNKNOWN":
                return SolveResult("UNKNOWN", set(), total_steps)
            if res.status == "HISTORY_INCONSISTENT":
                if is_exact_prefix and li < len(cuts) - 1:
                    self._prefix_cache[self._prefix_cache_key(c_end, active_may, must_op_ids)] = (
                        "HISTORY_INCONSISTENT",
                        frozenset(),
                    )
                return SolveResult("HISTORY_INCONSISTENT", set(), total_steps)

            cur_states = res.states
            if is_exact_prefix and li < len(cuts) - 1:
                self._prefix_cache[self._prefix_cache_key(c_end, active_may, must_op_ids)] = (
                    "OK",
                    frozenset(cur_states),
                )
            prev_cut = c_end

        return SolveResult("OK", cur_states, max(1, total_steps))

    def find_witness_for_obs(
        self,
        inv_ns: int,
        resp_ns: int,
        must_read_op_ids: set[int],
        target_obs: State,
        budget_left: int,
        *,
        forbidden_op_ids: set[int] | None = None,
    ) -> tuple[str, set[int] | None, int]:
        """Check if `target_obs` is reachable (with optional forbidden ops) and return one witness D."""
        if budget_left <= 0:
            return "UNKNOWN", None, 0

        mm = compute_must_may(
            self.writes,
            self.inv_times,
            inv_ns,
            resp_ns,
            must_read_op_ids,
            wal_ordered=self.wal_ordered,
            ack_as_ok=self.ack_as_ok,
        )
        if not mm.consistent:
            return "UNREACHABLE", None, 1

        active_may = mm.active_may
        must_op_ids = mm.must_op_ids
        is_exact_prefix = mm.is_exact_prefix

        if forbidden_op_ids:
            is_exact_prefix = False
            forb = _expand_forbidden(
                active_may,
                forbidden_op_ids,
                wal_ordered=self.wal_ordered,
                ack_as_ok=self.ack_as_ok,
            )
            if forb & must_op_ids:
                return "UNREACHABLE", None, 1
            active_may = tuple(w for w in active_may if w.op_id not in forb)

        if not active_may:
            return ("REACHABLE", set(), 1) if target_obs is None else ("UNREACHABLE", None, 1)

        cuts = compute_barrier_cuts(
            active_may,
            must_op_ids,
            wal_ordered=self.wal_ordered,
            ack_as_ok=self.ack_as_ok,
        )

        start_layer_idx = 0
        cur_states: set[State] = {None}
        total_steps = 0

        if is_exact_prefix and len(cuts) > 1:
            first_opt_idx = len(active_may)
            for idx, w in enumerate(active_may):
                if w.op_id not in must_op_ids:
                    first_opt_idx = idx
                    break
            for li in range(len(cuts) - 2, -1, -1):
                c_end = cuts[li]
                if c_end > first_opt_idx:
                    continue
                ckey = self._prefix_cache_key(c_end, active_may, must_op_ids)
                cached = self._prefix_cache.get(ckey)
                if cached is not None:
                    c_status, c_states = cached
                    total_steps += 1
                    if total_steps > budget_left:
                        return "UNKNOWN", None, total_steps
                    if c_status == "HISTORY_INCONSISTENT":
                        return "UNREACHABLE", None, total_steps
                    cur_states = set(c_states)
                    start_layer_idx = li + 1
                    break

        layer_witnesses: list[dict[State, tuple[State, tuple[int, ...]]]] = []
        prev_cut = 0 if start_layer_idx == 0 else cuts[start_layer_idx - 1]

        for li in range(start_layer_idx, len(cuts)):
            c_end = cuts[li]
            graph = build_edges(
                active_may[prev_cut:c_end],
                must_op_ids,
                wal_ordered=self.wal_ordered,
                ack_as_ok=self.ack_as_ok,
            )
            if graph is None:
                return "UNREACHABLE", None, max(1, total_steps + 1)
            status, wmap, steps = _solve_layer_with_witnesses(
                graph, cur_states, budget_left - total_steps
            )
            total_steps += steps
            if status == "UNKNOWN":
                return "UNKNOWN", None, total_steps
            if status == "HISTORY_INCONSISTENT":
                return "UNREACHABLE", None, total_steps
            layer_witnesses.append(wmap)
            cur_states = set(wmap.keys())
            prev_cut = c_end

        if target_obs not in cur_states:
            return "UNREACHABLE", None, max(1, total_steps)

        witness_ops: set[int] = set()
        if start_layer_idx > 0:
            for w in active_may[: cuts[start_layer_idx - 1]]:
                witness_ops.add(w.op_id)
        s_back: State = target_obs
        for wmap in reversed(layer_witnesses):
            prev_s, exec_ids = wmap[s_back]
            witness_ops.update(exec_ids)
            s_back = prev_s
        return "REACHABLE", witness_ops, max(1, total_steps)

    def compute_forced_writes(
        self,
        inv_ns: int,
        resp_ns: int,
        must_read_op_ids: set[int],
        obs: State,
        budget_left: int,
    ) -> tuple[str, list[int] | None, int]:
        """Compute writes in May \\ Must forced by `obs` (specs/01 §5.5 & specs/09 §3.1)."""
        mm = compute_must_may(
            self.writes,
            self.inv_times,
            inv_ns,
            resp_ns,
            must_read_op_ids,
            wal_ordered=self.wal_ordered,
            ack_as_ok=self.ack_as_ok,
        )
        if not mm.consistent:
            return "OK", None, 1

        active_may = mm.active_may
        must_op_ids = mm.must_op_ids
        non_must = [w for w in active_may if w.op_id not in must_op_ids]
        if not non_must:
            return "OK", [], 0

        closed_must = set(must_op_ids)
        frontier = [w for w in active_may if w.op_id in closed_must]
        remaining_non_must = list(non_must)
        while frontier and remaining_non_must:
            next_frontier: list[Operation] = []
            still_optional: list[Operation] = []
            for w1 in remaining_non_must:
                if any(
                    has_forcing_edge(
                        w1, w2, wal_ordered=self.wal_ordered, ack_as_ok=self.ack_as_ok
                    )
                    for w2 in frontier
                ):
                    closed_must.add(w1.op_id)
                    next_frontier.append(w1)
                else:
                    still_optional.append(w1)
            frontier = next_frontier
            remaining_non_must = still_optional

        optional_ids = [w.op_id for w in remaining_non_must]
        if not optional_ids:
            return "OK", [], 0

        status, witness0, total_steps = self.find_witness_for_obs(
            inv_ns, resp_ns, must_read_op_ids, obs, budget_left
        )
        if status == "UNKNOWN":
            return "UNKNOWN", None, total_steps
        if status != "REACHABLE" or witness0 is None:
            return "OK", None, total_steps

        candidates = {oid for oid in optional_ids if oid in witness0}
        forced: list[int] = []
        for oid in sorted(candidates):
            if oid not in candidates:
                continue
            st, w_alt, st_steps = self.find_witness_for_obs(
                inv_ns,
                resp_ns,
                must_read_op_ids,
                obs,
                budget_left - total_steps,
                forbidden_op_ids={oid},
            )
            total_steps += st_steps
            if st == "UNKNOWN":
                return "UNKNOWN", None, total_steps
            if st == "UNREACHABLE":
                forced.append(oid)
            elif w_alt is not None:
                candidates &= w_alt

        forced.sort()
        return "OK", forced, total_steps


def compute_admissible(
    writes: list[Operation],
    inv_ns: int,
    resp_ns: int,
    must_read_op_ids: set[int] | None = None,
    *,
    wal_ordered: bool = False,
    ack_as_ok: bool = False,
    drop_indet: bool = False,
    budget: int = 1_000_000,
) -> SolveResult:
    """Stateless convenience entry point to compute S_adm for one key and read interval."""
    solver = KeySolver(
        writes,
        wal_ordered=wal_ordered,
        ack_as_ok=ack_as_ok,
        drop_indet=drop_indet,
    )
    return solver.compute_admissible(inv_ns, resp_ns, must_read_op_ids or set(), budget)
