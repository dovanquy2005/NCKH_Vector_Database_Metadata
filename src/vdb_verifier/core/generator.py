"""Deterministic vector & dataset generator satisfying delta > 2*epsilon.

Aligned with Section 2.1 (Eq. 1), Section 6.1 (Table 11), and Section 6.2 (Table 12).
"""

from __future__ import annotations

import hashlib
from enum import StrEnum

import numpy as np

from vdb_verifier.core.models import AbstractRecord, MetadataRecord


class QuantizationMode(StrEnum):
    """Reference quantization / representation modes at d=128 (Section 2.1)."""

    FLOAT32 = "float32"
    HALFVEC_FP16 = "halfvec"
    SQ8 = "sq8"


# Safe upper-bound representation error epsilon_L2 at d=128 (Section 2.1)
REFERENCE_EPSILON_L2: dict[QuantizationMode, float] = {
    QuantizationMode.FLOAT32: 2.70e-6,
    QuantizationMode.HALFVEC_FP16: 2.21e-2,
    QuantizationMode.SQ8: 4.45e-2,
}

BRANDS: tuple[str, ...] = ("Alpha", "Beta", "Gamma", "Delta", "Epsilon")


def get_epsilon(
    mode: QuantizationMode = QuantizationMode.FLOAT32,
    epsilon_override: float | None = None,
) -> float:
    """Return epsilon bound, preferring Pilot-calibrated override if provided."""
    if epsilon_override is not None:
        if epsilon_override < 0:
            raise ValueError("epsilon_override must be non-negative.")
        return epsilon_override
    return REFERENCE_EPSILON_L2[mode]


def _seed_bytes(workload_seed: int, obj_id: int, version: int, attempt: int = 0) -> int:
    h = hashlib.sha256(f"{workload_seed}:{obj_id}:{version}:{attempt}".encode("ascii")).digest()
    return int.from_bytes(h[:8], byteorder="little", signed=False)


def _sample_unit_vector(seed_int: int, dim: int) -> np.ndarray:
    rng = np.random.default_rng(seed_int)
    raw = rng.standard_normal(dim).astype(np.float64)
    norm = float(np.linalg.norm(raw))
    if norm == 0.0:
        raw[0] = 1.0
        norm = 1.0
    vec = (raw / norm).astype(np.float32)
    # Re-normalize in float32 for tight L2=1.0 precision
    norm32 = float(np.linalg.norm(vec))
    return (vec / np.float32(norm32)).astype(np.float32)


def l2_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)))


def generate_vector(
    obj_id: int,
    version: int,
    workload_seed: int,
    dim: int = 128,
    epsilon: float = REFERENCE_EPSILON_L2[QuantizationMode.FLOAT32],
    prev_vector: np.ndarray | None = None,
) -> np.ndarray:
    """Deterministically generate L2-normalized float32 vector V(id, version, seed).

    Guarantees Eq. (1): ||v^(k+1) - v^(k)||_2 > 2 * epsilon when prev_vector is given
    (or automatically computes v^(version-1) when version > 0 and prev_vector is omitted).
    """
    if dim <= 0:
        raise ValueError("dim must be positive.")
    if version < 0:
        raise ValueError("version must be non-negative.")

    min_delta = 2.0 * epsilon
    if min_delta >= 2.0:
        raise ValueError(
            f"Impossible separation on unit sphere: 2*epsilon={min_delta} >= 2.0 (diameter)."
        )

    if prev_vector is None and version > 0:
        prev_vector = generate_vector(
            obj_id=obj_id,
            version=version - 1,
            workload_seed=workload_seed,
            dim=dim,
            epsilon=epsilon,
        )

    for attempt in range(1000):
        candidate = _sample_unit_vector(
            _seed_bytes(workload_seed, obj_id, version, attempt), dim=dim
        )
        if prev_vector is None or l2_distance(candidate, prev_vector) > min_delta:
            return candidate

    raise RuntimeError(
        f"Failed to satisfy delta > 2*epsilon ({min_delta}) after 1000 deterministic attempts."
    )


def check_separation_invariant(vectors: dict[int, np.ndarray], epsilon: float) -> bool:
    """Verify pairwise Eq. (1): ||v_i - v_j||_2 > 2*epsilon across all candidate versions."""
    min_delta = 2.0 * epsilon
    versions = sorted(vectors.keys())
    for i in range(len(versions)):
        for j in range(i + 1, len(versions)):
            if l2_distance(vectors[versions[i]], vectors[versions[j]]) <= min_delta:
                return False
    return True


def infer_vector_version(
    observed_vector: np.ndarray | list[float],
    candidate_versions: dict[int, np.ndarray],
    epsilon: float,
) -> int | None:
    """Identify which version k matches observed_vector within tolerance ||v_hat - v_k|| <= epsilon.

    Returns None (NOT-OBSERVABLE) if candidate_versions fail Eq. (1) or if 0 / >1 versions match.
    """
    if not candidate_versions:
        return None
    if not check_separation_invariant(candidate_versions, epsilon):
        return None

    obs = np.asarray(observed_vector, dtype=np.float64)
    matches = [ver for ver, vec in candidate_versions.items() if l2_distance(obs, vec) <= epsilon]
    if len(matches) == 1:
        return matches[0]
    return None


def generate_metadata(
    obj_id: int,
    version: int,
    workload_seed: int,
    allow_nulls: bool = True,
) -> MetadataRecord:
    """Deterministically generate unified metadata fields (Table 12)."""
    rng = np.random.default_rng(_seed_bytes(workload_seed, obj_id, version, attempt=9999))
    brand = None if (allow_nulls and int(rng.integers(0, 10)) == 0) else BRANDS[int(rng.integers(0, len(BRANDS)))]
    category_id = int(rng.integers(1, 21))
    price = round(float(rng.uniform(5.0, 200.0)), 2)
    stock_quantity = int(rng.integers(0, 500))
    is_active = bool(rng.integers(0, 2) == 1)
    partition_key = obj_id % 16

    return MetadataRecord(
        partition_key=partition_key,
        brand=brand,
        product_name=f"item_{obj_id}_v{version}",
        category_id=category_id,
        stock_quantity=stock_quantity,
        price=price,
        is_active=is_active,
    )


def generate_record(
    obj_id: int,
    version: int,
    workload_seed: int,
    dim: int = 128,
    epsilon: float = REFERENCE_EPSILON_L2[QuantizationMode.FLOAT32],
    allow_nulls: bool = True,
) -> AbstractRecord:
    """Generate full abstract record O = (id, v, m, tau)."""
    vec = generate_vector(
        obj_id=obj_id,
        version=version,
        workload_seed=workload_seed,
        dim=dim,
        epsilon=epsilon,
    )
    meta = generate_metadata(
        obj_id=obj_id,
        version=version,
        workload_seed=workload_seed,
        allow_nulls=allow_nulls,
    )
    return AbstractRecord(id=obj_id, vector=vec.tolist(), metadata=meta, version=version)


def generate_initial_dataset(
    num_records: int,
    workload_seed: int,
    dim: int = 128,
    epsilon: float = REFERENCE_EPSILON_L2[QuantizationMode.FLOAT32],
) -> tuple[list[AbstractRecord], str]:
    """Generate initial version-0 dataset and its deterministic SHA-256 digest."""
    hasher = hashlib.sha256()
    records: list[AbstractRecord] = []
    for obj_id in range(num_records):
        rec = generate_record(
            obj_id=obj_id,
            version=0,
            workload_seed=workload_seed,
            dim=dim,
            epsilon=epsilon,
        )
        records.append(rec)
        hasher.update(rec.model_dump_json().encode("utf-8"))
        hasher.update(b"\n")
    return records, hasher.hexdigest()
