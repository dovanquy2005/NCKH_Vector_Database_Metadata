"""Deterministic workload & vector generator aligned with Spec v1.1
(BanGiao_2026-11-28: specs/04 §2-3, specs/07, DECISION_LOG D-009).

Key differences from v1:
  - Replaces 4*sqrt(d)*u with specs/07 tolerances:
      * PG: eps_dec = 0.0 (bit-exact float32 round-trip, PG-07)
      * Qdrant: eps_dec = 1e-4 (L2 norm, QD-10)
      * delta_min = 0.1 separation between distinct versions of the same key
      * tau_score = 1e-4, tau (tie) = 2e-4
  - Vector decoding by wid (retries share wid and are exempt from delta_min).
  - Non-null metadata schema: {category, brand, price, is_active, batch_id, m_wid}.
  - Initial partial load (initial_fraction = 0.8) + nominal-state key steering (D-009).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import numpy as np

# Frozen tolerances from specs/07 §3
DELTA_MIN: float = 0.1
EPS_DEC_PG: float = 0.0
EPS_DEC_QDRANT: float = 1e-4
TAU_SCORE: float = 1e-4
TAU_TIE: float = 2e-4

# Seed ranges (specs/08 §7)
DEV_SEED_MIN = 400
DEV_SEED_MAX = 999
CONFIRM_SEED_MIN = 10000

CATEGORIES: tuple[str, ...] = ("electronics", "books", "apparel", "home", "sports")
BRANDS_V11: tuple[str, ...] = ("Alpha", "Beta", "Gamma", "Delta", "Epsilon")


def _pcg_seed(run_seed: int, key: int, wid: int, attempt: int = 0) -> int:
    """Băm SHA-256 bộ (run_seed, key, wid, attempt) thành hạt giống 64-bit tất định cho PCG64."""
    digest = hashlib.sha256(f"{run_seed}:{key}:{wid}:{attempt}".encode("ascii")).digest()
    return int.from_bytes(digest[:8], byteorder="little", signed=False)


def sample_unit_vector_f32(seed_int: int, dim: int = 128) -> np.ndarray:
    """Sinh vector ngẫu nhiên chuẩn N(0, I_d), chuẩn hóa độ dài L2 bằng float64 rồi ép về float32."""
    rng = np.random.default_rng(np.random.PCG64(seed_int))
    raw = rng.standard_normal(dim).astype(np.float64)
    norm = float(np.linalg.norm(raw))
    if norm == 0.0:
        raw[0] = 1.0
        norm = 1.0
    return (raw / norm).astype(np.float32)


def cosine_distance_f64(a: np.ndarray, b: np.ndarray) -> float:
    """Tính khoảng cách cosine chính xác 1 - (a·b)/(||a|| ||b||) bằng float64 phía client."""
    af = np.asarray(a, dtype=np.float64)
    bf = np.asarray(b, dtype=np.float64)
    denom = float(np.linalg.norm(af) * np.linalg.norm(bf))
    if denom == 0.0:
        return 1.0
    return float(1.0 - float(np.dot(af, bf)) / denom)


def l2_norm_diff_f64(a: np.ndarray, b: np.ndarray) -> float:
    """Tính khoảng cách Euclid (chuẩn L2) ||a - b||_2 bằng float64."""
    return float(np.linalg.norm(np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)))


def vector_sha256(vec: np.ndarray) -> str:
    """Tính mã băm SHA-256 trên mảng byte float32 của vector để lưu dấu vết gọn trong log."""
    arr = np.ascontiguousarray(vec, dtype=np.float32)
    return hashlib.sha256(arr.tobytes()).hexdigest()


def generate_versioned_vector(
    run_seed: int,
    key: int,
    wid: int,
    existing_vectors: list[np.ndarray] | None = None,
    dim: int = 128,
    delta_min: float = DELTA_MIN,
) -> np.ndarray:
    """Sinh vector đơn vị float32 tất định cho (key, wid), đảm bảo cách mọi phiên bản cũ >= delta_min (0.1)."""
    prior = existing_vectors or []
    for attempt in range(256):
        cand = sample_unit_vector_f32(_pcg_seed(run_seed, key, wid, attempt), dim=dim)
        # Chỉ nhận vector nếu cách tất cả phiên bản trước đó của cùng khóa ít nhất delta_min
        if all(l2_norm_diff_f64(cand, prev) >= delta_min for prev in prior):
            return cand
    raise RuntimeError(f"Could not satisfy delta_min={delta_min} for key={key}, wid={wid}")


def generate_query_vector(run_seed: int, query_seq: int, dim: int = 128) -> np.ndarray:
    """Sinh vector truy vấn q tất định theo (run_seed, query_seq) cho lệnh SEARCH."""
    return sample_unit_vector_f32(_pcg_seed(run_seed, -1, query_seq, 0), dim=dim)


def generate_metadata(
    run_seed: int,
    key: int,
    m_wid: int,
    batch_id: int = 0,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sinh bộ 6 trường metadata NOT NULL (category, brand, price, is_active, batch_id, m_wid)."""
    rng = np.random.default_rng(np.random.PCG64(_pcg_seed(run_seed, key, m_wid, 77)))
    meta: dict[str, Any] = {
        "category": str(CATEGORIES[int(rng.integers(0, len(CATEGORIES)))]),
        "brand": str(BRANDS_V11[int(rng.integers(0, len(BRANDS_V11)))]),
        "price": int(rng.integers(10, 1000)),
        "is_active": bool(int(rng.integers(0, 2)) == 1),
        "batch_id": int(batch_id),
        "m_wid": int(m_wid),
    }
    if overrides:
        meta.update(overrides)
    return meta


@dataclass(frozen=True)
class DecodeResult:
    """Kết quả giải mã 1 vector đọc về: OK (khớp đúng 1 wid), FABRICATED (bịa), hoặc AMBIGUOUS (mơ hồ)."""

    status: str  # "OK" | "FABRICATED" | "AMBIGUOUS"
    wid: int | None
    candidates: tuple[int, ...]


def decode_vec(
    observed: np.ndarray,
    candidates: dict[int, np.ndarray],
    system: str = "postgresql+pgvector",
    eps_dec: float | None = None,
) -> DecodeResult:
    """Giải mã vector DB trả về (observed) -> mã lần ghi wid (kiểm Cổng 2 / thuộc tính P6).

    - PostgreSQL/pgvector: so khớp từng bit float32 (eps_dec == 0.0).
    - Qdrant: so khoảng cách L2 ||v_hat - vec(w)||_2 <= eps_dec (1e-4).
    """
    obs_f32 = np.ascontiguousarray(observed, dtype=np.float32)
    is_pg = "pg" in system.lower() or "postgres" in system.lower()
    tol = (EPS_DEC_PG if is_pg else EPS_DEC_QDRANT) if eps_dec is None else eps_dec

    matched: list[int] = []
    if tol == 0.0:
        # Chế độ khớp từng bit (PG): so trực tiếp chuỗi byte float32
        obs_bytes = obs_f32.tobytes()
        for wid, ref in candidates.items():
            if np.ascontiguousarray(ref, dtype=np.float32).tobytes() == obs_bytes:
                matched.append(wid)
    else:
        # Chế độ có dung sai (Qdrant): chấp nhận sai lệch chuẩn L2 <= tol
        for wid, ref in candidates.items():
            if l2_norm_diff_f64(obs_f32, ref) <= tol:
                matched.append(wid)

    if len(matched) == 1:
        return DecodeResult(status="OK", wid=matched[0], candidates=(matched[0],))
    if len(matched) == 0:
        return DecodeResult(status="FABRICATED", wid=None, candidates=())
    return DecodeResult(status="AMBIGUOUS", wid=None, candidates=tuple(sorted(matched)))


class NominalKeySteerer:
    """Bộ điều hướng chọn khóa tất định (D-009): nạp ban đầu 80% khóa và ưu tiên khóa hợp lý.

    Theo dõi trạng thái danh nghĩa của khóa (không đọc DB) để lệnh INSERT ưu tiên khóa chưa có,
    còn lệnh DELETE ưu tiên khóa đang tồn tại (thử tối đa 20 lần).
    """

    def __init__(
        self,
        n_keys: int,
        run_seed: int,
        initial_fraction: float = 0.8,
        zipf_alpha: float | None = None,
    ) -> None:
        self.n_keys = n_keys
        self.run_seed = run_seed
        self.initial_fraction = initial_fraction
        self.zipf_alpha = zipf_alpha
        self.rng = np.random.default_rng(np.random.PCG64(_pcg_seed(run_seed, 0, 0, 1)))

        all_keys = list(range(1, n_keys + 1))
        n_init = int(round(n_keys * initial_fraction))
        chosen = self.rng.choice(all_keys, size=n_init, replace=False) if n_init > 0 else []
        self.initial_keys: list[int] = sorted(int(k) for k in chosen)
        self.nominal_present: set[int] = set(self.initial_keys)

    def _draw_key(self) -> int:
        """Bốc ngẫu nhiên 1 khóa theo phân phối đều hoặc Zipf (nếu bật khóa nóng)."""
        if self.zipf_alpha is not None and self.zipf_alpha > 1.0:
            k = int(self.rng.zipf(self.zipf_alpha))
            return ((k - 1) % self.n_keys) + 1
        return int(self.rng.integers(1, self.n_keys + 1))

    def pick_key(self, op_type: str, max_tries: int = 20) -> int:
        """Chọn khóa phù hợp cho từng loại thao tác (INSERT/DELETE/UPSERT) và cập nhật trạng thái danh nghĩa."""
        key = self._draw_key()
        if op_type == "INSERT":
            for _ in range(max_tries):
                if key not in self.nominal_present:
                    break
                key = self._draw_key()
            self.nominal_present.add(key)
        elif op_type == "DELETE":
            for _ in range(max_tries):
                if key in self.nominal_present:
                    break
                key = self._draw_key()
            self.nominal_present.discard(key)
        elif op_type == "UPSERT":
            self.nominal_present.add(key)
        return key


def schedule_sha256(schedule: list[dict[str, Any]]) -> str:
    """Tính mã băm SHA-256 của lịch trình workload để chứng minh khả năng tái lập."""
    canonical = json.dumps(schedule, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()
