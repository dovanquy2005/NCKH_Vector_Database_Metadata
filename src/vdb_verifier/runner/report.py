"""7 Analytical Metrics Reporter & Standardized Conclusion Generator (Section 9.2 & p. 17)."""

from __future__ import annotations

from dataclasses import dataclass

from vdb_verifier.core.models import VerdictLabel, VerdictRecord


@dataclass(slots=True)
class SevenMetricsSummary:
    """Seven mandatory evaluation metrics (Section 9.2)."""

    total_applicable: int
    pass_count: int
    violation_v_count: int
    violation_r_count: int
    violation_app_count: int
    indeterminate_count: int
    unknown_count: int
    not_observable_count: int
    violation_v_rate: float
    violation_r_rate: float
    decisive_rate: float
    fpr: float
    fpr_ci_95: tuple[float, float]
    fnr: float
    mutation_sensitivity: float
    mean_recall_at_k: float | None
    mean_jaccard: float | None
    mean_recovery_time_ms: float | None
    mean_replay_rate: float | None


def compute_seven_metrics(
    verdicts: list[VerdictRecord],
    *,
    fpr: float = 0.0,
    fpr_ci_95: tuple[float, float] = (0.0, 0.01),
    fnr: float = 0.0,
    mutation_sensitivity: float = 1.0,
    recall_scores: list[float] | None = None,
    jaccard_scores: list[float] | None = None,
    recovery_times_ms: list[float] | None = None,
    replay_rates: list[float] | None = None,
) -> SevenMetricsSummary:
    """Aggregate 7 metrics strictly excluding NOT-OBSERVABLE from denominator
    and never merging UNKNOWN/INDETERMINATE into PASS (Section 9.2).
    """
    pass_c = sum(1 for v in verdicts if v.label == VerdictLabel.PASS)
    vv_c = sum(1 for v in verdicts if v.label == VerdictLabel.VIOLATION_V)
    vr_c = sum(1 for v in verdicts if v.label == VerdictLabel.VIOLATION_R)
    vapp_c = sum(1 for v in verdicts if v.label == VerdictLabel.VIOLATION_APP)
    ind_c = sum(1 for v in verdicts if v.label == VerdictLabel.INDETERMINATE)
    unk_c = sum(1 for v in verdicts if v.label == VerdictLabel.UNKNOWN)
    na_c = sum(1 for v in verdicts if v.label == VerdictLabel.NOT_OBSERVABLE)

    applicable = len(verdicts) - na_c
    decisive = pass_c + vv_c + vr_c + vapp_c

    return SevenMetricsSummary(
        total_applicable=applicable,
        pass_count=pass_c,
        violation_v_count=vv_c,
        violation_r_count=vr_c,
        violation_app_count=vapp_c,
        indeterminate_count=ind_c,
        unknown_count=unk_c,
        not_observable_count=na_c,
        violation_v_rate=(vv_c / applicable) if applicable > 0 else 0.0,
        violation_r_rate=(vr_c / applicable) if applicable > 0 else 0.0,
        decisive_rate=(decisive / applicable) if applicable > 0 else 1.0,
        fpr=fpr,
        fpr_ci_95=fpr_ci_95,
        fnr=fnr,
        mutation_sensitivity=mutation_sensitivity,
        mean_recall_at_k=(sum(recall_scores) / len(recall_scores)) if recall_scores else None,
        mean_jaccard=(sum(jaccard_scores) / len(jaccard_scores)) if jaccard_scores else None,
        mean_recovery_time_ms=(
            (sum(recovery_times_ms) / len(recovery_times_ms)) if recovery_times_ms else None
        ),
        mean_replay_rate=(sum(replay_rates) / len(replay_rates)) if replay_rates else None,
    )


def format_standardized_conclusion(
    sut_release: str,
    metrics: SevenMetricsSummary,
    k_runs: int,
) -> str:
    """Render the exact standardized scientific conclusion statement (PDF p. 17)."""
    u_total = metrics.indeterminate_count + metrics.unknown_count + metrics.not_observable_count
    ci_str = f"[{metrics.fpr_ci_95[0] * 100:.2f}%, {metrics.fpr_ci_95[1] * 100:.2f}%]"
    return (
        f"Trong môi trường thực nghiệm gồm [{sut_release}] với các mã băm container image digest, "
        f"cấu hình, topology, ngữ nghĩa thao tác, mức nhất quán, đường đọc, tải công việc và lịch trình "
        f"tiêm lỗi được khóa trong manifest, bộ kiểm chứng đã ghi nhận {metrics.violation_v_count} trường hợp "
        f"VIOLATION-V, {metrics.violation_r_count} trường hợp VIOLATION-R, {metrics.pass_count} trường hợp PASS, "
        f"cùng {u_total} trường hợp INDETERMINATE / UNKNOWN / NOT-OBSERVABLE "
        f"(tỷ lệ phân định {metrics.decisive_rate * 100:.2f}%, trên tập kiểm soát âm đạt "
        f"FPR = {metrics.fpr * 100:.2f}% với khoảng tin cậy 95% là {ci_str} qua {k_runs} lượt chạy độc lập; "
        f"FNR = {metrics.fnr * 100:.2f}%). Kết quả này cung cấp bằng chứng thực nghiệm có truy vết trong "
        f"miền vận hành đã khai báo; nó không chứng minh tính đúng đắn tổng quát cho toàn bộ hệ thống. "
        f"Mọi phát biểu về cam kết nhà cung cấp chỉ giới hạn tại các mã bằng chứng trong Phụ lục A."
    )
