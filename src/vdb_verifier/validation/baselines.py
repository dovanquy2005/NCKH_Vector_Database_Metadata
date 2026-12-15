"""Baselines B1-B4 (specs/06 §7), tie-aware Recall@k (specs/06 §5 / R8),
and Holm-adjusted paired statistics (specs/08 §4) for RQ2.

Baselines:
  - B1: Naive ANN-vs-Exact set comparison (flags every ANN miss as a violation).
  - B2: Cardinality-only P4 check (original v1 formulation).
  - B3: Contract-unaware exact oracle (treats ACK as OK, flags permitted stale reads as violations).
  - B4: Concurrency-unaware checker (serializes history strictly by resp_ns).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from vdb_verifier.core.generator import TAU_TIE, cosine_distance_f64
from vdb_verifier.core.schema import (
    HistoryRecord,
    OpStatusV11,
    OpTypeV11,
    VerdictLabelV11,
    VerdictRecord,
)
from vdb_verifier.oracle.checker import SevenGateChecker, eval_filter_ast


@dataclass(frozen=True)
class BaselineComparison:
    baseline: str
    full_violations: int
    baseline_violations: int
    delta_false_alarms: int


def run_baseline_b1_naive_ann(
    records: list[HistoryRecord],
    values: dict[str, Any],
    exact_ground_truth: dict[int, set[int]],
) -> int:
    """Baseline B1 (ANN ngây thơ): so trực tiếp top-K của ANN với exact, thiếu bất kỳ ID nào tính là vi phạm."""
    violations = 0
    for rec in records:
        if rec.type != OpTypeV11.SEARCH or rec.status != OpStatusV11.OK:
            continue
        if rec.inputs.get("mode") != "ann":
            continue
        expected = exact_ground_truth.get(rec.op_id)
        if expected is None:
            continue
        got = {int(it["id"]) for it in (rec.outputs or [])}
        if expected - got:
            violations += 1
    return violations


def run_baseline_b2_cardinality_p4(
    records: list[HistoryRecord],
    expected_counts: dict[int, int],
) -> int:
    """Baseline B2 (P4 chỉ đếm số lượng): trả về ít hơn min(K, số khóa hợp lệ) -> báo vi phạm (không xét tập MustIn)."""
    violations = 0
    for rec in records:
        if rec.type != OpTypeV11.SEARCH or rec.status != OpStatusV11.OK:
            continue
        if rec.op_id not in expected_counts:
            continue
        k = int(rec.inputs.get("k", 10))
        got_n = len(rec.outputs or [])
        if got_n < min(k, expected_counts[rec.op_id]):
            violations += 1
    return violations


def run_baseline_b3_contract_unaware(
    checker: SevenGateChecker,
    records: list[HistoryRecord],
    values: dict[str, Any],
    contract: dict[str, Any],
) -> int:
    """Baseline B3 (bỏ qua hợp đồng): ép mọi ACK thành OK và ép ngữ nghĩa về sync_linearizable để đếm số báo oan."""
    forced_records = [
        rec.model_copy(update={"status": OpStatusV11.OK}) if rec.status == OpStatusV11.ACK else rec
        for rec in records
    ]
    forced_contract = {**contract, "semantics": "sync_linearizable"}
    verdicts, _, _ = checker.check_bundle(forced_records, values, forced_contract)
    return sum(
        1 for v in verdicts if v.verdict in (VerdictLabelV11.VIOLATION_V, VerdictLabelV11.VIOLATION_R)
    )


def run_baseline_b4_sequential(
    checker: SevenGateChecker,
    records: list[HistoryRecord],
    values: dict[str, Any],
    contract: dict[str, Any],
) -> int:
    """Baseline B4 (bỏ qua đồng thời): xếp tuần tự mọi thao tác theo resp_ns (xóa chồng lấn thời gian) rồi chấm lại."""
    ordered = sorted(records, key=lambda r: (r.resp_ns, r.op_id))
    seq_records: list[HistoryRecord] = []
    for idx, rec in enumerate(ordered):
        t_start = idx * 10
        t_end = idx * 10 + 5
        seq_records.append(rec.model_copy(update={"inv_ns": t_start, "resp_ns": t_end}))
    verdicts, _, _ = checker.check_bundle(seq_records, values, contract)
    return sum(
        1 for v in verdicts if v.verdict in (VerdictLabelV11.VIOLATION_V, VerdictLabelV11.VIOLATION_R)
    )


def recall_at_k_tie_aware(
    returned_ids: list[int],
    all_eligible_dists: dict[int, float],
    k: int,
    tau: float = TAU_TIE,
) -> float:
    """Tính Recall@K có xét hòa khoảng cách trong ngưỡng tau trên cửa sổ yên tĩnh (giá trị luôn <= 1.0)."""
    if not all_eligible_dists or k <= 0:
        return 1.0
    sorted_items = sorted(all_eligible_dists.items(), key=lambda kv: kv[1])
    k_eff = min(k, len(sorted_items))
    cutoff = sorted_items[k_eff - 1][1] + tau
    tie_top_k = {kid for kid, d in sorted_items if d <= cutoff}
    hits = len(set(returned_ids) & tie_top_k)
    return min(1.0, hits / float(k_eff))


def holm_bonferroni(p_values: list[float], alpha: float = 0.05) -> list[dict[str, Any]]:
    """Hiệu chỉnh kiểm định bội Holm–Bonferroni (họ 8 kiểm định RQ2) để kiểm soát tỷ lệ sai lầm loại I."""
    m = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda kv: kv[1])
    results: list[dict[str, Any]] = [{} for _ in range(m)]
    running_max = 0.0
    rejected_so_far = True
    for rank, (orig_idx, p) in enumerate(indexed):
        adj = min(1.0, max(running_max, p * (m - rank)))
        running_max = adj
        rej = rejected_so_far and (adj < alpha)
        if not rej:
            rejected_so_far = False
        results[orig_idx] = {"p_raw": p, "p_holm": adj, "reject": rej}
    return results


def compute_exact_ground_truth_for_quiescent_search(
    state_by_key: dict[int, tuple[int, int] | None],
    query_vec: np.ndarray,
    flt: dict[str, Any] | None,
    values: dict[str, Any],
    k: int,
) -> tuple[set[int], dict[int, float]]:
    """Tính tập top-K chính xác và khoảng cách toàn bộ khóa hợp lệ phía client trên một trạng thái tĩnh."""
    vec_map = values.get("vectors", {})
    meta_map = values.get("meta", {})
    eligible: dict[int, float] = {}
    for kid, st in state_by_key.items():
        if st is None:
            continue
        meta = meta_map.get(str(st[1]), meta_map.get(st[1]))
        if not eval_filter_ast(flt, meta):
            continue
        vec = vec_map.get(str(st[0]), vec_map.get(st[0]))
        if vec is not None:
            eligible[kid] = cosine_distance_f64(query_vec, np.asarray(vec, dtype=np.float32))
    top_ids = {kid for kid, _ in sorted(eligible.items(), key=lambda kv: kv[1])[:k]}
    return top_ids, eligible


def summarize_full_vs_baselines(
    full_verdicts: list[VerdictRecord],
    b1: int,
    b2: int,
    b3: int,
    b4: int,
) -> list[BaselineComparison]:
    """Tổng hợp độ lệch số ca báo lỗi sai (delta_false_alarms) giữa phương pháp đầy đủ và 4 baseline B1–B4."""
    full_v = sum(
        1 for v in full_verdicts if v.verdict in (VerdictLabelV11.VIOLATION_V, VerdictLabelV11.VIOLATION_R)
    )
    return [
        BaselineComparison("B1_naive_ann", full_v, b1, b1 - full_v),
        BaselineComparison("B2_cardinality_p4", full_v, b2, b2 - full_v),
        BaselineComparison("B3_contract_unaware", full_v, b3, b3 - full_v),
        BaselineComparison("B4_concurrency_unaware", full_v, b4, b4 - full_v),
    ]
