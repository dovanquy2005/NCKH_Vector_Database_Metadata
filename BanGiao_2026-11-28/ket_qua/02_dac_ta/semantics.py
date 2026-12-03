"""Executable specification prototype, version 1.1 (specs/01, 03, 06, 07).

Purpose: make the definitions unambiguous and test them on minimal histories.
This is NOT reference model A or B (Phase 2, Task 2.6); those must be written
independently. This prototype may serve only as a third differential oracle on
small fixtures.

v1.1 changes (reports/07, section H): evidence-based INSERT precondition (C1),
HISTORY-INCONSISTENT (L6), settle time for INDET writes with order-only edges
(H2), one property per inadmissible observation (H3), group-atomic
APP-INVARIANT (H4), read-induced Must (M1), permitted_anomaly (M3),
decode by wid (M4), W3/W4, P4 cardinality, ANN-SHORTFALL, tie-aware recall,
P7b (M2), no default tau (L4).

Brute force, exponential in the number of unordered writes per key; bounded by
`budget` (UNKNOWN). Pure Python 3.10+, no dependencies.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Optional

State = Optional[tuple]  # None (= absent) or (vid, mid)

WRITE_TYPES = {"UPSERT", "INSERT", "UPDATE_VECTOR", "UPDATE_META", "DELETE", "GROUP"}
OVERWRITE_TYPES = {"UPSERT", "INSERT", "GROUP"}
SYNC_LINEARIZABLE = "sync_linearizable"
ASYNC_ORDERED = "async_ordered"


@dataclass(frozen=True)
class Op:
    id: int
    client: int
    type: str
    key: Optional[int]
    inv: float
    resp: float
    status: str                      # OK | ACK | FAIL | INDET
    wid: Optional[int] = None
    opid: Optional[int] = None
    rowcount: Optional[int] = None   # evidence; None = not reported
    gid: Optional[int] = None
    settle: Optional[float] = None   # INDET only: time after which it can no longer take effect
    subs: tuple = ()                 # GROUP only (group-atomic view, H4)


@dataclass(frozen=True)
class Verdict:
    verdict: str                     # PASS | PASS-COND | VIOLATION | APP-INVARIANT |
                                     # HISTORY-INCONSISTENT | UNKNOWN
    prop: Optional[str] = None       # property charged (one per observation, H3)
    permitted_anomaly: bool = False  # M3
    reason: str = ""


class BudgetExceeded(Exception):
    """Checker budget exhausted -> verdict UNKNOWN (specs/06)."""


def precedes(a: Op, b: Op) -> bool:
    return a.resp < b.inv


# ---------------------------------------------------------- effect relations
def force_edge(w1: Op, w2: Op, contract: str) -> bool:
    """w1 =>f w2: if w2 took effect then w1 took effect before it (specs/01 §4)."""
    if w1.key != w2.key or "FAIL" in (w1.status, w2.status):
        return False
    if w1.status == "OK" and precedes(w1, w2):
        return True
    return (contract == ASYNC_ORDERED and w1.opid is not None
            and w2.opid is not None and w1.opid < w2.opid)


def order_edge(w1: Op, w2: Op, contract: str) -> bool:
    """w1 ->o w2: if both took effect, w1 took effect first. Superset of
    force edges; adds settled INDET writes (H2), which are NOT forced."""
    if force_edge(w1, w2, contract):
        return True
    return (w1.key == w2.key and w1.status == "INDET" and w1.settle is not None
            and w2.status != "FAIL" and w1.settle < w2.inv)


def apply(w: Op, s: State) -> tuple[bool, State]:
    """Effect of w on key state s -> (precondition_ok, new_state).
    Preconditions come only from evidence fields (rowcount), never from the
    operation type alone (C1)."""
    if w.type == "GROUP":
        for sub in w.subs:
            if sub.status == "FAIL":
                continue
            ok, s = apply(sub, s)
            if not ok:
                return False, s
        return True, s
    t, ok = w.type, w.status == "OK"
    if ok and w.rowcount == 1 and t != "UPSERT" and (s is None) != (t == "INSERT"):
        return False, s          # rowcount 1: INSERT needs absent; UPDATE/DELETE need present
    if ok and w.rowcount == 0:
        return (s is not None) if t == "INSERT" else (s is None), s
    if t == "UPSERT":
        return True, (w.wid, w.wid)
    if t == "INSERT":            # no evidence: insert if absent, else no-op (Qdrant insert_only)
        return True, (w.wid, w.wid) if s is None else s
    if s is None:
        return True, None
    if t == "DELETE":
        return True, None
    if t == "UPDATE_VECTOR":
        return True, (w.wid, s[1])
    if t == "UPDATE_META":
        return True, (s[0], w.wid)
    raise ValueError(t)


def group_atomic(ops: list[Op]) -> list[Op]:
    """Replace each multi-write gid group (same key) by one composite op (H4)."""
    groups: dict = {}
    for o in ops:
        if o.type in WRITE_TYPES and o.gid is not None:
            groups.setdefault((o.gid, o.key), []).append(o)
    out, done = [], set()
    for o in ops:
        g = groups.get((o.gid, o.key)) if o.type in WRITE_TYPES and o.gid is not None else None
        if not g or len(g) < 2:
            out.append(o)
            continue
        if (o.gid, o.key) in done:
            continue
        done.add((o.gid, o.key))
        sts = {x.status for x in g}
        status = "OK" if sts == {"OK"} else "FAIL" if sts == {"FAIL"} else "INDET"
        settle = (max(x.settle or x.resp for x in g)
                  if all(x.status != "INDET" or x.settle is not None for x in g) else None)
        g = sorted(g, key=lambda x: x.inv)
        out.append(Op(g[0].id, g[0].client, "GROUP", o.key, g[0].inv, max(x.resp for x in g),
                      status, wid=g[-1].wid, gid=o.gid,
                      settle=settle if status == "INDET" else None, subs=tuple(g)))
    return out


# --------------------------------------------------------- admissible states
def _explore(q: Op, key: int, ops: list[Op], init: State, contract: str,
             extra_must: frozenset = frozenset(), treat_indet_as_fail: bool = False,
             ack_as_ok: bool = False, forbid: frozenset = frozenset(),
             budget: int = 200_000) -> set:
    """Return S_adm. Memoised on (remaining writes, excluded force-predecessors
    of remaining writes, state), which determine every future step."""
    writes = [w for w in ops if w.type in WRITE_TYPES and w.key == key
              and w.status != "FAIL" and w.id != q.id]
    if treat_indet_as_fail:
        writes = [w for w in writes if w.status != "INDET"]
    if ack_as_ok:
        writes = [Op(**{**w.__dict__, "status": "OK"}) if w.status == "ACK" else w
                  for w in writes]
    by_id = {w.id: w for w in writes}
    must = {w.id for w in writes if w.status == "OK" and precedes(w, q)} | (
        set(extra_must) & set(by_id))
    may = {w.id for w in writes if w.inv < q.resp}
    fpred = {w.id: {v.id for v in writes if force_edge(v, w, contract)} for w in writes}
    opred = {w.id: {v.id for v in writes if order_edge(v, w, contract)} for w in writes}

    results: set = set()
    seen: set = set()
    steps = 0

    def dfs(inc: frozenset, exc: frozenset, s: State) -> None:
        nonlocal steps
        steps += 1
        if steps > budget:
            raise BudgetExceeded()
        if must & exc:
            return                      # a required write can no longer take effect
        remaining = frozenset(may - inc - exc)
        # inc = may - remaining - exc, so the future depends on remaining, s and
        # on which force-predecessors of remaining writes were excluded.
        blocked = frozenset(exc & set().union(*(fpred[w] for w in remaining))) if remaining else frozenset()
        if (remaining, blocked, s) in seen:
            return
        seen.add((remaining, blocked, s))
        if not (must & remaining):      # must ⊆ inc
            results.add(s)
        for wid in remaining:
            if not fpred[wid] <= inc:
                continue
            ok, s2 = apply(by_id[wid], s)
            if ok:
                dfs(inc | {wid}, exc | (opred[wid] - inc), s2)

    dfs(frozenset(), frozenset(forbid) & frozenset(may), init)
    return results


def admissible_states(q, key, ops, init, contract, **kw) -> set:
    """S_adm(Q, k) of specs/01 §5."""
    return _explore(q, key, ops, init, contract, **kw)


def forced_writes(q: Op, key: int, ops: list[Op], init: State, contract: str,
                  obs: State, extra_must: frozenset = frozenset()) -> frozenset:
    """Writes contained in every effect set that produces `obs` for read q:
    w is forced iff obs becomes unreachable when w is forbidden (M1)."""
    cands = [w.id for w in ops if w.type in WRITE_TYPES and w.key == key
             and w.status != "FAIL" and w.inv < q.resp]
    return frozenset(w for w in cands
                     if obs not in _explore(q, key, ops, init, contract,
                                            extra_must=extra_must, forbid=frozenset({w})))


def _charge(obs: State, adm: set, q: Op, key: int, ops: list[Op]) -> str:
    """One property per inadmissible observation, fixed precedence (H3)."""
    nonbot = [s for s in adm if s is not None]
    if obs is None:
        overlap = any(w.key == key and w.type in OVERWRITE_TYPES and w.inv < q.resp
                      and w.resp > q.inv for w in ops)
        return "P1c" if overlap else "P1b"
    if not nonbot:
        deleted = any(w.key == key and w.type == "DELETE" and w.status == "OK"
                      and precedes(w, q) for w in ops)
        return "P5" if deleted else "P1b"
    if obs[0] in {s[0] for s in nonbot} and obs[1] in {s[1] for s in nonbot}:
        return "P2"          # torn: each component admissible, pair is not
    return "P0"              # freshness: stale or not-yet-possible version


def classify_state_obs(obs: State, q: Op, key: int, ops: list[Op], init: State,
                       contract: str, extra_must: frozenset = frozenset(),
                       check_app: bool = False, budget: int = 200_000) -> Verdict:
    """Verdict for one observed key state (GET, or one item of a SEARCH)."""
    try:
        adm = admissible_states(q, key, ops, init, contract,
                                extra_must=extra_must, budget=budget)
        if not adm:
            return Verdict("HISTORY-INCONSISTENT", None, reason="S_adm is empty")
        if obs not in adm:
            return Verdict("VIOLATION", _charge(obs, adm, q, key, ops))
        permitted = False
        if contract == ASYNC_ORDERED:
            ref = admissible_states(q, key, ops, init, SYNC_LINEARIZABLE,
                                    extra_must=extra_must, ack_as_ok=True, budget=budget)
            permitted = obs not in ref
        if check_app:
            grp = admissible_states(q, key, group_atomic(ops), init, contract,
                                    extra_must=frozenset(), budget=budget)
            if obs not in grp:
                return Verdict("APP-INVARIANT", "P2-APP", permitted)
        strict = admissible_states(q, key, ops, init, contract, extra_must=extra_must,
                                   treat_indet_as_fail=True, budget=budget)
        return Verdict("PASS" if obs in strict else "PASS-COND", None, permitted)
    except BudgetExceeded:
        return Verdict("UNKNOWN", None, reason="budget")


def check_gets(ops: list[Op], observed: dict, init: dict, contract: str,
               check_app: bool = False) -> dict:
    """Check all GETs of a history in order of completion, with read-induced
    Must (M1, sound for sync_linearizable): if an earlier completed read R
    (R precedes Q) could only have been produced by effect sets containing W,
    then W must have taken effect before Q."""
    out: dict = {}
    reads = sorted((o for o in ops if o.type == "GET"), key=lambda o: o.resp)
    inter: dict = {}  # read id -> frozenset of writes forced by its observation
    for q in reads:
        k = q.key
        extra = frozenset()
        if contract == SYNC_LINEARIZABLE:
            for r in reads:
                if r.key == k and precedes(r, q) and r.id in inter:
                    extra |= inter[r.id]
        v = classify_state_obs(observed[q.id], q, k, ops, init.get(k), contract,
                               extra_must=extra, check_app=check_app)
        out[q.id] = v
        if v.verdict in ("PASS", "PASS-COND", "APP-INVARIANT"):
            try:
                inter[q.id] = forced_writes(q, k, ops, init.get(k), contract,
                                            observed[q.id], extra_must=extra)
            except BudgetExceeded:
                pass
    return out


# ------------------------------------------------------------ decoding (P6)
def decode_vec(v_hat, candidates: dict, eps: float) -> tuple[str, Optional[int]]:
    """candidates: wid -> vector. Retries share one wid, so they are one
    candidate (M4). eps = 0 means bit-exact comparison (PostgreSQL)."""
    hits = [w for w, v in candidates.items()
            if (list(v) == list(v_hat) if eps == 0 else
                math.dist(v, v_hat) <= eps)]
    if len(hits) == 1:
        return "OK", hits[0]
    return ("NONE", None) if not hits else ("AMBIGUOUS", None)


# ------------------------------------------------------- P7b monotonic reads
def monotonic_reads(write_states: list, observed: list) -> bool:
    """write_states: states produced by one sequential writer, in order
    (index 0 = initial). observed: same client's sequential read states."""
    idx = [write_states.index(o) for o in observed]
    return all(a <= b for a, b in zip(idx, idx[1:]))


# ----------------------------------------------------------- SEARCH semantics
def cosine_distance(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return 1.0 - dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


@dataclass
class SearchContext:
    q: Op
    ops: list
    init: dict          # key -> State
    contract: str
    vec: dict           # wid -> vector
    meta: dict          # wid -> dict
    query: list
    pred: Callable[[dict], bool]
    k: int
    tau: float          # tie tolerance (specs/07): no default (L4)
    tau_score: float
    adm: dict = field(default_factory=dict)

    def adm_of(self, y: int) -> set:
        if y not in self.adm:
            self.adm[y] = admissible_states(self.q, y, self.ops, self.init.get(y), self.contract)
        return self.adm[y]

    def elig(self, s: State) -> bool:
        return s is not None and self.pred(self.meta[s[1]])

    def dist(self, s: State) -> float:
        return cosine_distance(self.query, self.vec[s[0]])

    def poss_elig(self, y: int) -> bool:
        return any(self.elig(s) for s in self.adm_of(y))

    def def_elig(self, y: int) -> bool:
        a = self.adm_of(y)
        return bool(a) and all(self.elig(s) for s in a)

    def must_in(self, keys) -> set:
        """O(n^2) reference definition; Phase 2 must use sort + binary search (L5)."""
        dmin = {z: min(self.dist(s) for s in self.adm_of(z) if self.elig(s))
                for z in keys if self.poss_elig(z)}
        out = set()
        for y in keys:
            if self.def_elig(y):
                dmax = max(self.dist(s) for s in self.adm_of(y))
                if sum(1 for z, d in dmin.items() if z != y and d <= dmax + self.tau) < self.k:
                    out.add(y)
        return out


def check_search(ctx: SearchContext, keys, result: list, mode: str) -> list[tuple]:
    """Gates 1, 3 and 4 of specs/06 for one SEARCH.
    result: list of (key, observed_state_or_None, score_or_None) in returned order;
    score is a distance. Returns list of (verdict, key, property, reason)."""
    out = []
    ids = [r[0] for r in result]
    if len(ids) != len(set(ids)):
        out.append(("VIOLATION", None, "W1", "duplicate key in result"))
    if len(ids) > ctx.k:
        out.append(("VIOLATION", None, "W2", "more than K results"))
    for y, obs, score in result:
        if score is not None and obs is not None and abs(score - ctx.dist(obs)) > ctx.tau_score:
            out.append(("VIOLATION", y, "W3", "score differs from recomputed distance"))
    if mode == "exact":
        scores = [r[2] if r[2] is not None else (ctx.dist(r[1]) if r[1] else None) for r in result]
        scores = [s for s in scores if s is not None]
        if any(b < a - ctx.tau for a, b in zip(scores, scores[1:])):
            out.append(("VIOLATION", None, "W4", "exact results not in distance order"))
    for y, obs, _ in result:
        if not ctx.adm_of(y):
            out.append(("HISTORY-INCONSISTENT", y, None, "S_adm is empty"))
        elif not ctx.poss_elig(y):
            out.append(("VIOLATION", y, "P3", "returned key not possibly eligible"))
        elif obs is not None:
            if obs not in ctx.adm_of(y):
                out.append(("VIOLATION", y, _charge(obs, ctx.adm_of(y), ctx.q, y, ctx.ops),
                            "returned state not admissible"))
            elif not ctx.elig(obs):
                out.append(("VIOLATION", y, "P3", "returned state does not satisfy F"))
    n_def = sum(1 for y in keys if ctx.def_elig(y))
    missing = ctx.must_in(keys) - set(ids)
    if mode == "exact":
        for y in sorted(missing):
            out.append(("VIOLATION", y, "P4", "MustIn key missing"))
        if len(ids) < min(ctx.k, n_def):
            out.append(("VIOLATION", None, "P4", "fewer than min(K, |DefElig|) results"))
    else:
        for y in sorted(missing):
            out.append(("ANN-MISS", y, None, "MustIn key missing (recall)"))
        if len(ids) < min(ctx.k, n_def):
            out.append(("ANN-SHORTFALL", None, None, "fewer than min(K, |DefElig|) results"))
    return out or [("PASS", None, None, "")]


def recall_quiescent(ctx: SearchContext, keys, result: list) -> float:
    """Tie-aware recall for quiescent windows (L3): hits are returned eligible
    keys within D_K + tau; denominator min(K, |eligible|). Always <= 1."""
    elig = sorted(ctx.dist(next(iter(ctx.adm_of(y)))) for y in keys if ctx.def_elig(y))
    if not elig:
        return 1.0
    d_k = elig[min(ctx.k, len(elig)) - 1]
    hits = sum(1 for y, _, _ in result
               if ctx.def_elig(y) and ctx.dist(next(iter(ctx.adm_of(y)))) <= d_k + ctx.tau)
    return min(hits, ctx.k) / min(ctx.k, len(elig))
