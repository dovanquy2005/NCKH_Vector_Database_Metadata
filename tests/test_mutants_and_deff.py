"""Unit tests for Task 2.6 & 2.7: 8-Group Mutation Testing (RQ3) and Table 16 DEFF Statistics."""

from __future__ import annotations

import pytest

from vdb_verifier.validation.mutants import MutantGroup, run_8_group_mutation_suite
from vdb_verifier.validation.stats_deff import (
    clustered_wilson_ci,
    compute_clustered_budget,
    compute_deff,
    estimate_icc_rho,
    n_independent,
    rule_of_three_upper,
)


def test_8_group_mutation_suite_kills_all_applicable_and_excludes_na() -> None:
    report = run_8_group_mutation_suite()
    assert len(report.per_group) == len(MutantGroup) == 8
    assert report.equivalent_or_na >= 1
    assert report.applicable_mutants >= 8
    assert report.killed_mutants == report.applicable_mutants
    assert report.sensitivity == 1.0


@pytest.mark.parametrize(
    ("p", "n05", "n01", "n_clust_005", "k_005", "n_clust_010", "k_010"),
    [
        (0.0500, 59, 90, 1532, 4, 3004, 7),
        (0.0100, 299, 459, 7760, 16, 15220, 31),
        (0.0050, 598, 919, 15519, 32, 30439, 61),
        (0.0010, 2995, 4603, 77721, 156, 152446, 305),
        (0.0005, 5990, 9209, 155441, 311, 304892, 610),
        (0.0001, 29956, 46050, 777359, 1555, 1524761, 3050),
    ],
)
def test_deff_exact_match_with_table_16(
    p: float,
    n05: int,
    n01: int,
    n_clust_005: int,
    k_005: int,
    n_clust_010: int,
    k_010: int,
) -> None:
    assert n_independent(0.05, p) == n05
    assert n_independent(0.01, p) == n01

    b05 = compute_clustered_budget(alpha=0.05, target_p=p, cluster_size_m=500, rho=0.05)
    assert b05.deff == pytest.approx(25.95)
    assert b05.n_clustered == n_clust_005
    assert b05.k_runs == k_005

    b10 = compute_clustered_budget(alpha=0.05, target_p=p, cluster_size_m=500, rho=0.10)
    assert b10.deff == pytest.approx(50.90)
    assert b10.n_clustered == n_clust_010
    assert b10.k_runs == k_010


def test_icc_rho_rule_of_three_and_wilson_ci() -> None:
    # Single run of 10,000 checks with rho=0.10 -> DEFF = 1000.9 (example in Section 8.3)
    assert compute_deff(10_000, 0.10) == pytest.approx(1000.9)
    assert rule_of_three_upper(300) == pytest.approx(0.01)

    # Identical outcomes within clusters, distinct across clusters -> rho = 1.0
    assert estimate_icc_rho([[1, 1, 1, 1], [0, 0, 0, 0]]) == pytest.approx(1.0)
    # Zero variance -> rho = 0.0
    assert estimate_icc_rho([[0, 0, 0], [0, 0, 0]]) == 0.0

    lo, hi = clustered_wilson_ci(successes=0, total_checks=7760, deff=25.95, alpha=0.05)
    assert lo == 0.0
    assert 0.0 < hi < 0.02
