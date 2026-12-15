"""Bộ giải vét cạn: thử mọi tập ghi có hiệu lực và mọi thứ tự hợp lệ của từng tập."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations

from .graph import build_edges, compute_must_may
from .io_utils import Op, State


MAX_OPTIONAL_WRITES = 8


class BudgetExceeded(Exception):
    """Báo cho bộ giải dừng duyệt khi hết ngân sách bước."""


@dataclass
class AdmissibleResult:
    """Trạng thái chạy, tập trạng thái hợp lệ, số bước và các ghi bắt buộc cho mỗi trạng thái."""
    status: str  # "OK" | "UNKNOWN" | "HISTORY_INCONSISTENT"
    states: set[State]
    budget_used: int
    # Các ghi xuất hiện trong mọi tập có thể sinh ra trạng thái này.
    forced_writes_by_state: dict[State, set[int]]


def apply_write(w: Op, state: State) -> tuple[bool, State]:
    """Thử áp dụng một ghi lên trạng thái hiện tại. Chỉ dùng rowcount làm bằng chứng nếu ghi trả OK."""
    rc = w.rowcount if w.status == "OK" else None
    t = w.op_type

    if t == "UPSERT":
        if rc is not None and rc != 1:
            return False, state
        assert w.wid is not None
        return True, (w.wid, w.wid)

    if t == "INSERT":
        if rc == 1 and state is not None:
            return False, state
        if rc == 0 and state is None:
            return False, state
        if rc is not None and rc not in (0, 1):
            return False, state
        if state is None:
            assert w.wid is not None
            return True, (w.wid, w.wid)
        return True, state

    if t == "UPDATE_VECTOR":
        if rc == 1 and state is None:
            return False, state
        if rc == 0 and state is not None:
            return False, state
        if rc is not None and rc not in (0, 1):
            return False, state
        if state is not None:
            assert w.wid is not None
            return True, (w.wid, state[1])
        return True, None

    if t == "UPDATE_META":
        if rc == 1 and state is None:
            return False, state
        if rc == 0 and state is not None:
            return False, state
        if rc is not None and rc not in (0, 1):
            return False, state
        if state is not None:
            assert w.wid is not None
            return True, (state[0], w.wid)
        return True, None

    if t == "DELETE":
        if rc == 1 and state is None:
            return False, state
        if rc == 0 and state is not None:
            return False, state
        if rc is not None and rc not in (0, 1):
            return False, state
        return True, None

    raise ValueError(f"Unknown write op_type: {t!r}")


def compute_admissible(
    read_op: Op,
    key_writes: list[Op],
    semantics: str,
    must_read_ids: set[int],
    budget: int,
    *,
    exclude_indet: bool = False,
    treat_ack_as_ok: bool = False,
    initial_state: State = None,
) -> AdmissibleResult:
    """Thử mọi D thỏa Must ⊆ D ⊆ May, rồi duyệt mọi thứ tự topo của mỗi D để tìm trạng thái có thể đọc được."""
    steps = 0

    def tick() -> None:
        nonlocal steps
        steps += 1
        if steps > budget:
            raise BudgetExceeded()

    w_by_id, must_ids, may_ids = compute_must_may(
        read_op, key_writes, must_read_ids,
        exclude_indet=exclude_indet, treat_ack_as_ok=treat_ack_as_ok,
    )
    # Tập ghi có hiệu lực D phải chứa Must và chỉ lấy các ghi thuộc May.
    if not must_ids.issubset(may_ids):
        return AdmissibleResult("HISTORY_INCONSISTENT", set(), steps, {})

    optional_ids = sorted(may_ids - must_ids)

    # Quá 8 ghi tùy chọn thì dừng và trả UNKNOWN.
    if len(optional_ids) > MAX_OPTIONAL_WRITES:
        return AdmissibleResult("UNKNOWN", set(), steps, {})

    force_preds, order_succs, order_preds = build_edges(
        w_by_id, may_ids, semantics, treat_ack_as_ok
    )

    reached_states: set[State] = set()
    forced_writes_by_state: dict[State, set[int]] = {}

    try:
        # Thử từng tổ hợp ghi tùy chọn rồi ghép với Must để được D.
        for r in range(len(optional_ids) + 1):
            for opt_tuple in combinations(optional_ids, r):
                tick()
                d_set = must_ids.union(opt_tuple)

                # Bỏ D nếu có ghi thiếu tiền nhiệm bắt buộc theo ⇒f.
                closed = True
                for w_id in d_set:
                    if not force_preds[w_id].issubset(d_set):
                        closed = False
                        break
                if not closed:
                    continue

                # Đếm số tiền nhiệm →o trong D. Chỉ chọn ghi khi các tiền nhiệm đã được áp dụng.
                d_sorted = sorted(d_set)
                in_deg: dict[int, int] = {
                    u: sum(1 for p in order_preds[u] if p in d_set)
                    for u in d_sorted
                }
                succs_in_d: dict[int, list[int]] = {
                    u: [v for v in order_succs[u] if v in d_set]
                    for u in d_sorted
                }

                # Thử mọi thứ tự phù hợp với →o và cập nhật trạng thái sau mỗi ghi.
                n_d = len(d_sorted)
                used: set[int] = set()
                states_for_d: set[State] = set()

                tick()
                # Ngăn xếp giữ vị trí duyệt để quay lui sau khi thử xong một nhánh.
                stack: list[tuple[int | None, State, Iterator[int]]] = [
                    (None, initial_state, iter(d_sorted))
                ]
                while stack:
                    incoming, cur_state, candidates = stack[-1]
                    if len(used) == n_d:
                        states_for_d.add(cur_state)
                        candidate = None
                    else:
                        candidate = next(candidates, None)

                    if candidate is None:
                        # Quay lui và khôi phục số tiền nhiệm trước khi thử nhánh tiếp theo.
                        stack.pop()
                        if incoming is not None:
                            for successor in succs_in_d[incoming]:
                                in_deg[successor] += 1
                            used.remove(incoming)
                        continue

                    if candidate in used or in_deg[candidate] != 0:
                        continue
                    ok, next_state = apply_write(w_by_id[candidate], cur_state)
                    if not ok:
                        continue
                    used.add(candidate)
                    for successor in succs_in_d[candidate]:
                        in_deg[successor] -= 1
                    tick()
                    stack.append((candidate, next_state, iter(d_sorted)))

                # Lấy giao các tập D sinh cùng trạng thái để tính forced_writes.
                for st in states_for_d:
                    reached_states.add(st)
                    if st not in forced_writes_by_state:
                        forced_writes_by_state[st] = d_set.copy()
                    else:
                        forced_writes_by_state[st] &= d_set

    except BudgetExceeded:
        return AdmissibleResult("UNKNOWN", set(), budget, {})

    if not reached_states:
        return AdmissibleResult("HISTORY_INCONSISTENT", set(), steps, {})

    return AdmissibleResult("OK", reached_states, steps, forced_writes_by_state)


