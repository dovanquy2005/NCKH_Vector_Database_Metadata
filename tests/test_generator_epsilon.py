"""Unit tests for Task 1.3: Deterministic vector generator & delta > 2*epsilon invariant."""

from __future__ import annotations

import numpy as np
import pytest

from vdb_verifier.core.generator import (
    REFERENCE_EPSILON_L2,
    QuantizationMode,
    check_separation_invariant,
    generate_initial_dataset,
    generate_vector,
    infer_vector_version,
    l2_distance,
)


@pytest.mark.parametrize(
    "mode",
    [QuantizationMode.FLOAT32, QuantizationMode.HALFVEC_FP16, QuantizationMode.SQ8],
)
def test_vector_determinism_normalization_and_separation(mode: QuantizationMode) -> None:
    eps = REFERENCE_EPSILON_L2[mode]
    v0_a = generate_vector(obj_id=7, version=0, workload_seed=12345, dim=128, epsilon=eps)
    v0_b = generate_vector(obj_id=7, version=0, workload_seed=12345, dim=128, epsilon=eps)
    assert np.array_equal(v0_a, v0_b)
    assert v0_a.dtype == np.float32
    assert v0_a.shape == (128,)
    assert abs(float(np.linalg.norm(v0_a)) - 1.0) < 1e-5

    v1 = generate_vector(obj_id=7, version=1, workload_seed=12345, dim=128, epsilon=eps)
    v2 = generate_vector(obj_id=7, version=2, workload_seed=12345, dim=128, epsilon=eps)

    assert l2_distance(v0_a, v1) > 2.0 * eps
    assert l2_distance(v1, v2) > 2.0 * eps
    assert check_separation_invariant({0: v0_a, 1: v1, 2: v2}, epsilon=eps)


def test_infer_vector_version_within_epsilon_and_not_observable() -> None:
    eps = REFERENCE_EPSILON_L2[QuantizationMode.SQ8]
    v0 = generate_vector(obj_id=1, version=0, workload_seed=99, epsilon=eps)
    v1 = generate_vector(obj_id=1, version=1, workload_seed=99, epsilon=eps)
    candidates = {0: v0, 1: v1}

    # Perturb v1 by half of epsilon -> must still infer version 1
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(128)
    noise = noise / np.linalg.norm(noise) * (0.5 * eps)
    v1_noisy = v1 + noise
    assert infer_vector_version(v1_noisy, candidates, epsilon=eps) == 1

    # Violate Eq. (1): two candidates separated by <= 2*eps -> MUST return None (NOT-OBSERVABLE)
    v_too_close = v0 + (noise / np.linalg.norm(noise) * (1.5 * eps))
    assert infer_vector_version(v0, {0: v0, 1: v_too_close}, epsilon=eps) is None


def test_initial_dataset_hash_is_deterministic() -> None:
    recs_a, hash_a = generate_initial_dataset(num_records=25, workload_seed=2026)
    recs_b, hash_b = generate_initial_dataset(num_records=25, workload_seed=2026)
    assert len(recs_a) == 25
    assert recs_a == recs_b
    assert hash_a == hash_b
    assert len(hash_a) == 64
