"""Step 5: GET/SEARCH evaluation, Must_read propagation, filter AST, and float64 cosine distance."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime
import math
from typing import Any

from .graph import State, sort_states
from .io_utils import (
    Bundle,
    BundleValidationError,
    Contract,
    Operation,
    READ_TYPES,
    SEARCH_TYPES,
    Values,
    WRITE_TYPES,
    decode_get_observation,
)
from .solver import KeySolver, SolveResult


@dataclass(frozen=True, slots=True)
class GetResult:
    op_id: int
    key: int
    status: str
    admissible: list[list[int] | None] | None
    strict_admissible: list[list[int] | None] | None
    reference_admissible: list[list[int] | None] | None
    forced_writes: list[int] | None
    budget_used: int


@dataclass(frozen=True, slots=True)
class SearchResult:
    op_id: int
    status: str
    poss_elig: list[int]
    def_elig: list[int]
    must_in: list[int]
    n_min: int
    d_min: dict[str, float]
    d_max: dict[str, float]
    per_key_admissible: dict[str, list[list[int] | None]]
    budget_used: int


def _bool_safe_eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return a == b


def _coerce_comparable(a: Any, b: Any) -> tuple[Any, Any]:
    if isinstance(a, str) and isinstance(b, str):
        if ("T" in a or "-" in a) and ("T" in b or "-" in b):
            try:
                return datetime.fromisoformat(a), datetime.fromisoformat(b)
            except ValueError:
                pass
    return a, b


def _get_children(node: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("args", "clauses", "children", "filters"):
        if key in node:
            children = node[key]
            if not isinstance(children, list):
                raise BundleValidationError(f"Filter '{node['op']}' '{key}' must be a list")
            return children
    raise BundleValidationError(f"Filter '{node['op']}' missing child list (args/clauses/children)")


def _get_single_child(node: dict[str, Any]) -> dict[str, Any]:
    for key in ("arg", "clause", "child", "filter"):
        if key in node and node[key] is not None:
            child = node[key]
            if not isinstance(child, dict):
                raise BundleValidationError(f"Filter 'not' '{key}' must be a dict")
            return child
    for key in ("args", "clauses", "children", "filters"):
        if key in node:
            children = node[key]
            if isinstance(children, list) and len(children) == 1 and isinstance(children[0], dict):
                return children[0]
            raise BundleValidationError(f"Filter 'not' '{key}' must contain exactly 1 child dict")
    raise BundleValidationError(f"Filter 'not' missing child: {node!r}")


def _get_between_bounds(node: dict[str, Any]) -> tuple[Any, Any]:
    for lo_k, hi_k in (("low", "high"), ("lo", "hi"), ("min", "max"), ("gte", "lte")):
        if lo_k in node and hi_k in node:
            return node[lo_k], node[hi_k]
    for list_k in ("value", "values", "range", "bounds"):
        if list_k in node:
            pair = node[list_k]
            if isinstance(pair, list) and len(pair) == 2:
                return pair[0], pair[1]
    raise BundleValidationError(f"Filter 'between' missing bounds: {node!r}")


def eval_filter(node: dict[str, Any] | None, meta: dict[str, Any]) -> bool:
    """Evaluate canonical Filter AST (eq, in, between, and, or, not, comparisons) on harness meta."""
    if node is None:
        return True
    if not isinstance(node, dict):
        raise BundleValidationError(f"Filter node must be a dict or null, got {type(node).__name__}")

    raw_op = node.get("op")
    if not isinstance(raw_op, str):
        raise BundleValidationError(f"Filter node missing string 'op': {node!r}")
    op = raw_op.strip().lower()

    if op == "and":
        return all(eval_filter(child, meta) for child in _get_children(node))
    if op == "or":
        return any(eval_filter(child, meta) for child in _get_children(node))
    if op == "not":
        return not eval_filter(_get_single_child(node), meta)

    field = node.get("field")
    if not isinstance(field, str) or not field:
        raise BundleValidationError(f"Filter op '{op}' missing string 'field': {node!r}")
    if field not in meta:
        raise BundleValidationError(f"Filter references missing metadata field '{field}'")
    val = meta[field]

    if op == "eq":
        if "value" not in node:
            raise BundleValidationError(f"Filter 'eq' missing 'value': {node!r}")
        return _bool_safe_eq(val, node["value"])
    if op in ("ne", "neq"):
        if "value" not in node:
            raise BundleValidationError(f"Filter '{op}' missing 'value': {node!r}")
        return not _bool_safe_eq(val, node["value"])
    if op == "in":
        items = node.get("values", node.get("value"))
        if not isinstance(items, list):
            raise BundleValidationError(f"Filter 'in' requires list 'values'/'value': {node!r}")
        return any(_bool_safe_eq(val, item) for item in items)
    if op == "between":
        lo, hi = _get_between_bounds(node)
        v_lo, lo_c = _coerce_comparable(val, lo)
        v_hi, hi_c = _coerce_comparable(val, hi)
        return bool(lo_c <= v_lo and v_hi <= hi_c)
    if op in ("gt", "gte", "lt", "lte"):
        if "value" not in node:
            raise BundleValidationError(f"Filter '{op}' missing 'value': {node!r}")
        lhs, rhs = _coerce_comparable(val, node["value"])
        if op == "gt":
            return bool(lhs > rhs)
        if op == "gte":
            return bool(lhs >= rhs)
        if op == "lt":
            return bool(lhs < rhs)
        return bool(lhs <= rhs)

    raise BundleValidationError(f"Unsupported filter op {raw_op!r}")


def cosine_dist(q: tuple[float, ...], v: tuple[float, ...]) -> float:
    """Cosine distance 1 - (q . v) / (||q|| ||v||) computed in IEEE 754 float64 (specs/07)."""
    dot = 0.0
    nq2 = 0.0
    nv2 = 0.0
    for a, b in zip(q, v):
        dot += a * b
        nq2 += a * a
        nv2 += b * b
    denom = math.sqrt(nq2) * math.sqrt(nv2)
    if denom == 0.0:
        return 1.0
    sim = dot / denom
    if sim > 1.0:
        sim = 1.0
    elif sim < -1.0:
        sim = -1.0
    return 1.0 - sim


class SemanticsEngine:
    """Bundle-wide evaluator holding per-key KeySolvers and Must_read propagation state."""

    def __init__(self, bundle: Bundle, *, budget: int) -> None:
        self.bundle = bundle
        self.contract: Contract = bundle.contract
        self.budget = budget

        self._all_writes_by_key: dict[int, tuple[Operation, ...]] = {}
        self._gets_by_key: dict[int, list[Operation]] = {}
        self._has_any_ack_write = False

        writes_by_key_mut: dict[int, list[Operation]] = {}
        for op in bundle.operations:
            if op.op_type in WRITE_TYPES:
                assert op.key is not None
                writes_by_key_mut.setdefault(op.key, []).append(op)
                if op.status == "ACK":
                    self._has_any_ack_write = True
            elif op.op_type == "GET":
                assert op.key is not None
                self._gets_by_key.setdefault(op.key, []).append(op)

        for k, wlist in writes_by_key_mut.items():
            wlist.sort(key=lambda w: (w.inv_ns, w.resp_ns, w.op_id))
            self._all_writes_by_key[k] = tuple(wlist)

        for k, glist in self._gets_by_key.items():
            glist.sort(key=lambda g: (g.resp_ns, g.inv_ns, g.op_id))

        self.all_keys: tuple[int, ...] = tuple(sorted(self._all_writes_by_key.keys()))
        self.need_reference: bool = (
            self.contract.semantics == "async_ordered" or self._has_any_ack_write
        )

        self._main_solvers: dict[int, KeySolver] = {}
        self._strict_solvers: dict[int, KeySolver] = {}
        self._ref_solvers: dict[int, KeySolver] = {}

        self._gets_evaluated_keys: set[int] = set()
        self._get_results: dict[int, GetResult] = {}
        self._main_forced_by_key: dict[int, list[tuple[int, tuple[int, ...]]]] = {}
        self._strict_forced_by_key: dict[int, list[tuple[int, tuple[int, ...]]]] = {}
        self._ref_forced_by_key: dict[int, list[tuple[int, tuple[int, ...]]]] = {}

    def _main_solver(self, key: int) -> KeySolver:
        s = self._main_solvers.get(key)
        if s is None:
            s = KeySolver(
                list(self._all_writes_by_key.get(key, ())),
                wal_ordered=self.contract.wal_ordered,
                ack_as_ok=False,
                drop_indet=False,
            )
            self._main_solvers[key] = s
        return s

    def _strict_solver(self, key: int) -> KeySolver:
        s = self._strict_solvers.get(key)
        if s is None:
            s = KeySolver(
                list(self._all_writes_by_key.get(key, ())),
                wal_ordered=self.contract.wal_ordered,
                ack_as_ok=False,
                drop_indet=True,
            )
            self._strict_solvers[key] = s
        return s

    def _ref_solver(self, key: int) -> KeySolver:
        s = self._ref_solvers.get(key)
        if s is None:
            s = KeySolver(
                list(self._all_writes_by_key.get(key, ())),
                wal_ordered=False,
                ack_as_ok=True,
                drop_indet=False,
            )
            self._ref_solvers[key] = s
        return s

    @staticmethod
    def _collect_must_read(
        records: list[tuple[int, tuple[int, ...]]], inv_ns: int
    ) -> set[int]:
        out: set[int] = set()
        for r_resp, f_ops in records:
            if r_resp < inv_ns:
                out.update(f_ops)
        return out

    def ensure_key_gets_evaluated(self, key: int) -> None:
        """Evaluate all GET ops on `key` in resp_ns order so Must_read is exact."""
        if key in self._gets_evaluated_keys:
            return
        self._gets_evaluated_keys.add(key)

        gets = self._gets_by_key.get(key, [])
        if not gets:
            return

        main_solver = self._main_solver(key)
        strict_solver = self._strict_solver(key)
        ref_solver = self._ref_solver(key) if self.need_reference else None
        all_key_writes = self._all_writes_by_key.get(key, ())
        use_must_read = self.contract.semantics == "sync_linearizable"

        main_forced_rec = self._main_forced_by_key.setdefault(key, [])
        strict_forced_rec = self._strict_forced_by_key.setdefault(key, [])
        ref_forced_rec = self._ref_forced_by_key.setdefault(key, [])

        for g in gets:
            budget_left = self.budget
            total_steps = 0

            def _unknown() -> GetResult:
                return GetResult(
                    op_id=g.op_id,
                    key=key,
                    status="UNKNOWN",
                    admissible=None,
                    strict_admissible=None,
                    reference_admissible=None,
                    forced_writes=None,
                    budget_used=total_steps,
                )

            must_read_main = (
                self._collect_must_read(main_forced_rec, g.inv_ns) if use_must_read else set()
            )
            main_res = main_solver.compute_admissible(g.inv_ns, g.resp_ns, must_read_main, budget_left)
            total_steps += main_res.steps
            budget_left = self.budget - total_steps
            if main_res.status == "UNKNOWN":
                self._get_results[g.op_id] = _unknown()
                continue

            obs_ok, obs_state = decode_get_observation(
                g, all_key_writes, self.bundle.values, self.contract
            )
            forced_writes: list[int] | None = None
            if main_res.status == "OK" and obs_ok and obs_state in main_res.states:
                f_status, f_list, f_steps = main_solver.compute_forced_writes(
                    g.inv_ns, g.resp_ns, must_read_main, obs_state, budget_left
                )
                total_steps += f_steps
                budget_left = self.budget - total_steps
                if f_status == "UNKNOWN":
                    self._get_results[g.op_id] = _unknown()
                    continue
                forced_writes = f_list
                if use_must_read and forced_writes:
                    main_forced_rec.append((g.resp_ns, tuple(forced_writes)))

            must_read_strict = (
                self._collect_must_read(strict_forced_rec, g.inv_ns) if use_must_read else set()
            )
            strict_res = strict_solver.compute_admissible(
                g.inv_ns, g.resp_ns, must_read_strict, budget_left
            )
            total_steps += strict_res.steps
            budget_left = self.budget - total_steps
            if strict_res.status == "UNKNOWN":
                self._get_results[g.op_id] = _unknown()
                continue
            if use_must_read and strict_res.status == "OK" and obs_ok and obs_state in strict_res.states:
                sf_status, sf_list, sf_steps = strict_solver.compute_forced_writes(
                    g.inv_ns, g.resp_ns, must_read_strict, obs_state, budget_left
                )
                total_steps += sf_steps
                budget_left = self.budget - total_steps
                if sf_status == "UNKNOWN":
                    self._get_results[g.op_id] = _unknown()
                    continue
                if sf_list:
                    strict_forced_rec.append((g.resp_ns, tuple(sf_list)))

            ref_adm_sorted: list[list[int] | None] | None = None
            if ref_solver is not None:
                must_read_ref = self._collect_must_read(ref_forced_rec, g.inv_ns)
                ref_res = ref_solver.compute_admissible(
                    g.inv_ns, g.resp_ns, must_read_ref, budget_left
                )
                total_steps += ref_res.steps
                budget_left = self.budget - total_steps
                if ref_res.status == "UNKNOWN":
                    self._get_results[g.op_id] = _unknown()
                    continue
                ref_adm_sorted = sort_states(ref_res.states)
                if ref_res.status == "OK" and obs_ok and obs_state in ref_res.states:
                    rf_status, rf_list, rf_steps = ref_solver.compute_forced_writes(
                        g.inv_ns, g.resp_ns, must_read_ref, obs_state, budget_left
                    )
                    total_steps += rf_steps
                    budget_left = self.budget - total_steps
                    if rf_status == "UNKNOWN":
                        self._get_results[g.op_id] = _unknown()
                        continue
                    if rf_list:
                        ref_forced_rec.append((g.resp_ns, tuple(rf_list)))

            self._get_results[g.op_id] = GetResult(
                op_id=g.op_id,
                key=key,
                status=main_res.status,
                admissible=sort_states(main_res.states),
                strict_admissible=sort_states(strict_res.states),
                reference_admissible=ref_adm_sorted,
                forced_writes=forced_writes,
                budget_used=total_steps,
            )

    def admissible_for_search_key(
        self, key: int, inv_ns: int, resp_ns: int, budget_left: int
    ) -> SolveResult:
        if self.contract.semantics == "sync_linearizable":
            self.ensure_key_gets_evaluated(key)
            must_read = self._collect_must_read(
                self._main_forced_by_key.get(key, []), inv_ns
            )
        else:
            must_read = set()
        return self._main_solver(key).compute_admissible(inv_ns, resp_ns, must_read, budget_left)


def evaluate_get(op: Operation, engine: SemanticsEngine) -> GetResult:
    """Evaluate a GET operation using `engine` (respecting prior Must_read)."""
    assert op.key is not None
    engine.ensure_key_gets_evaluated(op.key)
    return engine._get_results[op.op_id]


def _resolve_query_vector(op: Operation, values: Values) -> tuple[float, ...]:
    qseq = op.inputs.get("query_seq")
    if qseq is not None:
        return values.queries[int(qseq)]
    qwid = op.inputs.get("query_wid")
    if qwid is not None:
        return values.vectors[int(qwid)]
    raise BundleValidationError(f"SEARCH op {op.op_id} missing query_seq / query_wid")


def _extract_output_keys(op: Operation) -> set[int]:
    out_keys: set[int] = set()
    outputs = op.outputs
    items: list[Any] | None = None
    if isinstance(outputs, list):
        items = outputs
    elif isinstance(outputs, dict):
        for field in ("search", "results", "hits"):
            cand = outputs.get(field)
            if isinstance(cand, list):
                items = cand
                break
    if items is not None:
        for item in items:
            if isinstance(item, dict):
                kid = item.get("id")
                if isinstance(kid, int) and not isinstance(kid, bool):
                    out_keys.add(kid)
    if op.op_type in ("SEARCH_ID", "GET_DUAL") and op.key is not None:
        out_keys.add(op.key)
    return out_keys


def _extract_id_filter(op: Operation) -> set[int] | None:
    raw = op.inputs.get("id_filter")
    if raw is None:
        if op.op_type in ("SEARCH_ID", "GET_DUAL") and op.key is not None:
            return {op.key}
        return None
    if isinstance(raw, int) and not isinstance(raw, bool):
        return {raw}
    if isinstance(raw, list):
        ids: set[int] = set()
        for item in raw:
            if isinstance(item, bool) or not isinstance(item, int):
                raise BundleValidationError(
                    f"SEARCH op {op.op_id} inputs.id_filter list contains non-int {item!r}"
                )
            ids.add(item)
        return ids
    raise BundleValidationError(
        f"SEARCH op {op.op_id} inputs.id_filter must be int, list[int], or null"
    )


def evaluate_search(op: Operation, engine: SemanticsEngine) -> SearchResult:
    """Evaluate SEARCH / SEARCH_ID / GET_DUAL with O(N log N) MustIn (specs/01 §6.2)."""
    values = engine.bundle.values
    tau = engine.contract.tau
    qvec = _resolve_query_vector(op, values)

    raw_k = op.inputs.get("k")
    if raw_k is None:
        if op.op_type in ("SEARCH_ID", "GET_DUAL"):
            k_limit = 1
        else:
            raise BundleValidationError(f"SEARCH op {op.op_id} missing inputs.k")
    elif isinstance(raw_k, bool) or not isinstance(raw_k, int) or raw_k < 0:
        raise BundleValidationError(f"SEARCH op {op.op_id} invalid inputs.k={raw_k!r}")
    else:
        k_limit = raw_k

    flt = op.inputs.get("filter")
    allowed_ids = _extract_id_filter(op)
    output_keys = _extract_output_keys(op)
    candidate_keys = (
        sorted(allowed_ids | output_keys)
        if allowed_ids is not None
        else sorted(set(engine.all_keys) | output_keys)
    )

    filter_cache: dict[int, bool] = {}
    dist_cache: dict[int, float] = {}

    def is_meta_elig(mid: int) -> bool:
        res = filter_cache.get(mid)
        if res is None:
            meta = values.meta.get(mid)
            if meta is None:
                raise BundleValidationError(f"Missing metadata for wid={mid}")
            res = eval_filter(flt, meta)
            filter_cache[mid] = res
        return res

    def get_dist(vid: int) -> float:
        d = dist_cache.get(vid)
        if d is None:
            vec = values.vectors.get(vid)
            if vec is None:
                raise BundleValidationError(f"Missing vector for wid={vid}")
            d = cosine_dist(qvec, vec)
            dist_cache[vid] = d
        return d

    poss_elig: list[int] = []
    def_elig: list[int] = []
    d_min_num: dict[int, float] = {}
    d_max_num: dict[int, float] = {}
    key_states: dict[int, set[State]] = {}

    total_steps = 0
    budget = engine.budget
    if budget <= 0:
        return SearchResult(op.op_id, "UNKNOWN", [], [], [], 0, {}, {}, {}, 0)

    for y in candidate_keys:
        if total_steps >= budget:
            return SearchResult(op.op_id, "UNKNOWN", [], [], [], 0, {}, {}, {}, total_steps)
        res = engine.admissible_for_search_key(y, op.inv_ns, op.resp_ns, budget - total_steps)
        total_steps += res.steps
        if res.status == "UNKNOWN" or total_steps > budget:
            return SearchResult(op.op_id, "UNKNOWN", [], [], [], 0, {}, {}, {}, total_steps)
        if res.status == "HISTORY_INCONSISTENT":
            return SearchResult(
                op.op_id, "HISTORY_INCONSISTENT", [], [], [], 0, {}, {}, {}, total_steps
            )

        states = res.states
        id_ok = allowed_ids is None or y in allowed_ids
        elig_dists: list[float] = []
        all_elig = id_ok and len(states) > 0

        if id_ok:
            for s in states:
                if s is None:
                    all_elig = False
                else:
                    vid, mid = s
                    if is_meta_elig(mid):
                        elig_dists.append(get_dist(vid))
                    else:
                        all_elig = False

        if elig_dists:
            poss_elig.append(y)
            d_min_num[y] = min(elig_dists)
            key_states[y] = states
            if all_elig:
                def_elig.append(y)
                d_max_num[y] = max(elig_dists)
        elif y in output_keys:
            key_states[y] = states

    sorted_dmin = sorted(d_min_num[z] for z in poss_elig)
    must_in: list[int] = []
    for y in def_elig:
        competitors = bisect_right(sorted_dmin, d_max_num[y] + tau) - 1
        if competitors < k_limit:
            must_in.append(y)

    return SearchResult(
        op_id=op.op_id,
        status="OK",
        poss_elig=poss_elig,
        def_elig=def_elig,
        must_in=must_in,
        n_min=min(k_limit, len(def_elig)),
        d_min={str(y): d_min_num[y] for y in poss_elig},
        d_max={str(y): d_max_num[y] for y in def_elig},
        per_key_admissible={str(y): sort_states(key_states[y]) for y in sorted(key_states)},
        budget_used=max(1, total_steps),
    )


def _get_to_dict(res: GetResult) -> dict[str, Any]:
    return {
        "op_id": res.op_id,
        "kind": "GET",
        "key": res.key,
        "status": res.status,
        "admissible": res.admissible,
        "strict_admissible": res.strict_admissible,
        "reference_admissible": res.reference_admissible,
        "forced_writes": res.forced_writes,
        "budget_used": res.budget_used,
    }


def _search_to_dict(res: SearchResult) -> dict[str, Any]:
    return {
        "op_id": res.op_id,
        "kind": "SEARCH",
        "status": res.status,
        "poss_elig": res.poss_elig,
        "def_elig": res.def_elig,
        "must_in": res.must_in,
        "n_min": res.n_min,
        "d_min": res.d_min,
        "d_max": res.d_max,
        "per_key_admissible": res.per_key_admissible,
        "budget_used": res.budget_used,
    }


def evaluate_bundle(
    bundle: Bundle,
    *,
    budget: int = 1_000_000,
    op_ids: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Evaluate all (or selected) read operations in `bundle`, sorted ascending by op_id."""
    engine = SemanticsEngine(bundle, budget=budget)
    read_ops = sorted(
        (
            op
            for op in bundle.operations
            if op.op_type in READ_TYPES and (op_ids is None or op.op_id in op_ids)
        ),
        key=lambda op: op.op_id,
    )
    records: list[dict[str, Any]] = []
    for op in read_ops:
        if op.op_type == "GET":
            records.append(_get_to_dict(evaluate_get(op, engine)))
        elif op.op_type in SEARCH_TYPES:
            records.append(_search_to_dict(evaluate_search(op, engine)))
    return records
