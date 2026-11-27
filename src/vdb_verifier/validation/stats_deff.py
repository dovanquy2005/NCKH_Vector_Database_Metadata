"""Clustered Sample Size & Design Effect (DEFF) Statistical Module.

Aligned with Section 8.3 (Eqs. 4-5, Table 16) and Appendix C.2 (Threshold Worksheet).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.stats import norm


@dataclass(frozen=True, slots=True)
class ClusteredBudget:
    alpha: float
    target_p: float
    cluster_size_m: int
    rho: float
    n_ind: int
    deff: float
    n_clustered: int
    k_runs: int


def n_independent(alpha: float, target_p: float) -> int:
    """Eq. (4): n_ind = ceil(ln(alpha) / ln(1 - p))."""
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must be in (0, 1).")
    if not (0.0 < target_p < 1.0):
        raise ValueError("target_p must be in (0, 1).")
    return math.ceil(math.log(alpha) / math.log(1.0 - target_p))


def rule_of_three_upper(n_ind: int) -> float:
    """Eq. (4) Rule-of-Three (k=0, alpha=0.05): p_upper ~ 3 / n_ind."""
    if n_ind <= 0:
        raise ValueError("n_ind must be positive.")
    return 3.0 / n_ind


def compute_deff(cluster_size_m: int, rho: float) -> float:
    """Eq. (4): DEFF = 1 + (m - 1) * rho."""
    if cluster_size_m < 1:
        raise ValueError("cluster_size_m must be >= 1.")
    if not (0.0 <= rho <= 1.0):
        raise ValueError("rho (ICC) must be in [0, 1].")
    return 1.0 + (cluster_size_m - 1) * rho


def compute_clustered_budget(
    alpha: float,
    target_p: float,
    cluster_size_m: int,
    rho: float,
) -> ClusteredBudget:
    """Eqs. (4)-(5): Compute N_clustered = ceil(n_ind * DEFF) and K_runs = ceil(N_clustered / m)."""
    n_ind = n_independent(alpha, target_p)
    deff = compute_deff(cluster_size_m, rho)
    n_clust = math.ceil(n_ind * deff)
    k_runs = math.ceil(n_clust / cluster_size_m)
    return ClusteredBudget(
        alpha=alpha,
        target_p=target_p,
        cluster_size_m=cluster_size_m,
        rho=rho,
        n_ind=n_ind,
        deff=deff,
        n_clustered=n_clust,
        k_runs=k_runs,
    )


def estimate_icc_rho(cluster_outcomes: list[list[int]]) -> float:
    """Estimate intraclass correlation rho via one-way ANOVA on binary Pilot run outcomes."""
    valid = [c for c in cluster_outcomes if len(c) > 0]
    k = len(valid)
    if k < 2:
        return 0.0

    n_total = sum(len(c) for c in valid)
    if n_total <= k:
        return 0.0

    grand_mean = sum(sum(c) for c in valid) / n_total
    ss_between = sum(len(c) * ((sum(c) / len(c)) - grand_mean) ** 2 for c in valid)
    ss_within = sum(
        sum((x - (sum(c) / len(c))) ** 2 for x in c) for c in valid
    )

    ms_between = ss_between / (k - 1)
    ms_within = ss_within / (n_total - k)
    if ms_between == 0.0 and ms_within == 0.0:
        return 0.0

    # Effective cluster size n0 for unbalanced/balanced clusters
    sum_n2 = sum(len(c) ** 2 for c in valid)
    n0 = (n_total - (sum_n2 / n_total)) / (k - 1)
    denom = ms_between + (n0 - 1.0) * ms_within
    if denom <= 0.0:
        return 0.0
    rho = (ms_between - ms_within) / denom
    return max(0.0, min(1.0, float(rho)))


def clustered_wilson_ci(
    successes: int,
    total_checks: int,
    deff: float,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Wilson score confidence interval adjusted by effective sample size n_eff = total / DEFF."""
    if total_checks <= 0 or deff < 1.0:
        raise ValueError("total_checks must be > 0 and deff >= 1.0.")
    if not (0 <= successes <= total_checks):
        raise ValueError("successes must be in [0, total_checks].")

    p_hat = successes / total_checks
    n_eff = total_checks / deff
    z = float(norm.ppf(1.0 - alpha / 2.0))
    z2 = z * z
    denom = 1.0 + z2 / n_eff
    center = (p_hat + z2 / (2.0 * n_eff)) / denom
    margin = (z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * n_eff)) / n_eff)) / denom
    return max(0.0, center - margin), min(1.0, center + margin)
