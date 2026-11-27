"""Unit tests for Task 2.5: Ground-Truth Corpora C1-C4 (RQ2 — FPR=0%, FNR=0%)."""

from __future__ import annotations

from vdb_verifier.validation.corpus_c1_c4 import evaluate_corpora_c1_c4


def test_corpora_c1_c4_zero_fpr_zero_fnr_full_c4() -> None:
    summary = evaluate_corpora_c1_c4()
    assert summary.c1_total >= 2
    assert summary.c2_total >= 4
    assert summary.c3_total >= 3
    assert summary.c4_total >= 2

    assert summary.fpr == 0.0
    assert summary.fnr == 0.0
    assert summary.c4_accuracy == 1.0
