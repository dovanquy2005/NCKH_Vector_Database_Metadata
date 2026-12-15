"""Independent P8 Per-Key Linearizability Checker (Brute-Force + Porcupine hook).

Aligned with BanGiao_2026-11-28 (DECISION_LOG D-010, D-011; reports/P2-04):
  - Checks single-key operations (INSERT, UPSERT, UPDATE_VEC, UPDATE_META, DELETE, GET).
  - Under sync_linearizable: returns PASS, HISTORY-INCONSISTENT, or UNKNOWN (budget).
  - Under async_ordered: returns N/A per specification.
  - Handles INDET writes via non-deterministic take-effect / skip choices bounded by settle_ns.
  - Detects both Type-A (late rowcount evidence) and Type-B (read-induced exclusion) violations
    that per-read local S_adm checks intentionally miss.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

import numpy as np

from vdb_verifier.core.generator import decode_vec
from vdb_verifier.core.schema import (
    HistoryRecord,
    HistoryVerdictRecord,
    OpStatusV11,
    OpTypeV11,
    PropIDV11,
    VerdictLabelV11,
)

State = tuple[int, int] | None


@dataclass(frozen=True)
class KeyEvent:
    op_id: int
    op_type: str
    inv_ns: int
    resp_ns: int
    status: str  # OK | FAIL | INDET
    wid: int | None
    rowcount: int | None
    settle_ns: int | None
    observed_state: State | str = None  # State for GET; "INVALID" if decode failed


def _apply_step(ev: KeyEvent, state: State) -> tuple[bool, State]:
    """Áp 1 sự kiện đơn khóa (GET hoặc lệnh ghi) lên trạng thái hiện tại để kiểm tra tuyến tính hóa P8."""
    if ev.op_type == "GET":
        return (ev.observed_state == state), state
    if ev.status == "FAIL":
        return True, state
    # Evidence-based preconditions from rowcount (C1)
    if ev.status == "OK" and ev.rowcount == 1 and ev.op_type != "UPSERT":
        if (state is None) != (ev.op_type == "INSERT"):
            return False, state
    if ev.status == "OK" and ev.rowcount == 0:
        if ev.op_type == "INSERT" and state is None:
            return False, state
        if ev.op_type != "INSERT" and state is not None:
            return False, state

    if ev.op_type == "UPSERT":
        assert ev.wid is not None
        return True, (ev.wid, ev.wid)
    if ev.op_type == "INSERT":
        assert ev.wid is not None
        return True, ((ev.wid, ev.wid) if state is None else state)
    if state is None:
        return True, None
    if ev.op_type == "DELETE":
        return True, None
    if ev.op_type in ("UPDATE_VECTOR", "UPDATE_VEC"):
        assert ev.wid is not None
        return True, (ev.wid, state[1])
    if ev.op_type == "UPDATE_META":
        assert ev.wid is not None
        return True, (state[0], ev.wid)
    return True, state


def check_key_linearizable_bruteforce(
    events: list[KeyEvent],
    budget: int = 200_000,
) -> tuple[VerdictLabelV11, str]:
    """Bộ kiểm tuyến tính hóa P8 vét cạn (DFS + nhớ đệm theo bitmask) cho toàn bộ lịch sử của 1 khóa.

    - Bảo toàn thứ tự thời gian thực (eff_end[i] < inv_ns[j] => i phải xảy ra trước j).
    - Với lệnh ghi INDET: thử cả 2 nhánh (đã áp dụng trước settle_ns, hoặc không tác động).
    - Trả về PASS (tuyến tính hóa được), HISTORY_INCONSISTENT (mâu thuẫn), hoặc UNKNOWN (hết budget).
    """
    active = [e for e in events if e.status != "FAIL"]
    n = len(active)
    if n == 0:
        return VerdictLabelV11.PASS, "empty"

    # Effective end time for real-time ordering
    eff_end = [
        (e.settle_ns if (e.status == "INDET" and e.settle_ns is not None) else e.resp_ns)
        for e in active
    ]
    # must_before[j] = bitmask of i that MUST complete/decide before j can linearize
    must_before = [0] * n
    for i in range(n):
        if active[i].status == "INDET" and active[i].settle_ns is None:
            continue
        for j in range(n):
            if i != j and eff_end[i] < active[j].inv_ns:
                must_before[j] |= 1 << i

    required_mask = 0
    for i, e in enumerate(active):
        if e.status == "OK":
            required_mask |= 1 << i

    steps = 0
    visited: set[tuple[int, State]] = set()

    def dfs(done_mask: int, state: State) -> bool | None:
        nonlocal steps
        if (done_mask & required_mask) == required_mask:
            return True
        if (done_mask, state) in visited:
            return False
        visited.add((done_mask, state))
        steps += 1
        if steps > budget:
            return None

        for i in range(n):
            bit = 1 << i
            if done_mask & bit:
                continue
            if (must_before[i] & ~done_mask) != 0:
                continue
            ev = active[i]
            # Option 1: linearize event i
            ok, nxt = _apply_step(ev, state)
            if ok:
                res = dfs(done_mask | bit, nxt)
                if res is not False:
                    return res
            # Option 2: if INDET write, it may also NOT take effect
            if ev.status == "INDET" and ev.op_type != "GET":
                res = dfs(done_mask | bit, state)
                if res is not False:
                    return res
        return False

    res = dfs(0, None)
    if res is True:
        return VerdictLabelV11.PASS, "linearizable"
    if res is None:
        return VerdictLabelV11.UNKNOWN, "p8_budget_exceeded"
    return VerdictLabelV11.HISTORY_INCONSISTENT, "not_linearizable"


def check_p8_history(
    records: list[HistoryRecord],
    values: dict[str, Any],
    contract: dict[str, Any],
    system: str = "postgresql+pgvector",
    budget_per_key: int = 200_000,
) -> list[HistoryVerdictRecord]:
    """Chạy kiểm tra tuyến tính hóa P8 cho từng khóa trên toàn lịch sử (trả N/A nếu hợp đồng async_ordered)."""
    semantics = str(contract.get("semantics", "sync_linearizable"))
    if semantics != "sync_linearizable":
        return [
            HistoryVerdictRecord(
                property=PropIDV11.P8,
                key=None,
                verdict=VerdictLabelV11.NA,
                checker="brute_force",
                reason_code="async_ordered_contract",
            )
        ]

    by_key: dict[int, list[HistoryRecord]] = {}
    for rec in records:
        if rec.key is None:
            continue
        if rec.type in (
            OpTypeV11.INSERT,
            OpTypeV11.UPSERT,
            OpTypeV11.UPDATE_VEC,
            OpTypeV11.UPDATE_META,
            OpTypeV11.DELETE,
            OpTypeV11.GET,
        ):
            by_key.setdefault(rec.key, []).append(rec)

    vec_map = values.get("vectors", {})
    out: list[HistoryVerdictRecord] = []
    for k in sorted(by_key.keys()):
        recs = sorted(by_key[k], key=lambda r: r.op_id)
        cand_vecs: dict[int, np.ndarray] = {}
        for r in recs:
            if r.wid is not None:
                raw = vec_map.get(str(r.wid), vec_map.get(r.wid))
                if raw is not None:
                    cand_vecs[r.wid] = np.asarray(raw, dtype=np.float32)

        events: list[KeyEvent] = []
        for r in recs:
            obs: State = None
            if r.type == OpTypeV11.GET:
                if r.status != OpStatusV11.OK:
                    continue
                o = r.outputs or {}
                if o.get("found"):
                    vb64 = o.get("vec_b64")
                    pl = o.get("payload") or {}
                    if vb64 is not None and "m_wid" in pl:
                        dec = decode_vec(
                            np.frombuffer(base64.b64decode(vb64), dtype=np.float32),
                            cand_vecs,
                            system=system,
                        )
                        if dec.status == "OK" and dec.wid is not None:
                            obs = (dec.wid, int(pl["m_wid"]))
                        else:
                            obs = (-1, -1)
                    else:
                        obs = (-1, -1)
            events.append(
                KeyEvent(
                    op_id=r.op_id,
                    op_type=r.type.value,
                    inv_ns=r.inv_ns,
                    resp_ns=r.resp_ns,
                    status=r.status.value,
                    wid=r.wid,
                    rowcount=r.rowcount,
                    settle_ns=r.settle_ns,
                    observed_state=obs,
                )
            )
        verdict, reason = check_key_linearizable_bruteforce(events, budget=budget_per_key)
        out.append(
            HistoryVerdictRecord(
                property=PropIDV11.P8,
                key=k,
                verdict=verdict,
                checker="brute_force",
                reason_code=reason,
            )
        )
    return out
