"""Scope B Scenario Suite aligned with BanGiao_2026-11-28 (specs/04, specs/05, D-001, D-006).

In-scope scenarios:
  - S1: Static existence (P1a, P3, P0)
  - S2: Single writer + concurrent readers (P0, P7a)
  - S3: Filtered search under concurrent metadata updates (P3, P4)
  - S4: Delete / leave-filter visibility (P0, P3, P5)
  - S5: Hot-key contention (P0, P2, P8)
  - S6: Two-statement app update Case A/B (P2-APP -> APP-INVARIANT, 0 DBMS violations)
  - S8: Intentional client-timeout INDET with settle_ns (PASS-COND)
  - S11: Profile sensitivity (PG RC/RR/SER; Qdrant WAIT vs NOWAIT)
  - S12: ANN negative control (low ef_search / hnsw_ef -> ANN-MISS/ANN-SHORTFALL, 0 violations)
  - S13: Known-bug positive control (Qdrant 1.19.2 vs 1.20.2: #11075 must+must_not, #11101 datetime)

Out-of-scope (deferred per D-001 / D-006): S7 (multi-key batch), S9 (crash), S10 (partition).
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

import numpy as np

from vdb_verifier.core.generator import (
    cosine_distance_f64,
    generate_metadata,
    generate_query_vector,
    generate_versioned_vector,
)
from vdb_verifier.core.schema import (
    HistoryRecord,
    OpStatusV11,
    OpTypeV11,
)

IN_SCOPE_SCENARIOS: tuple[str, ...] = (
    "S1",
    "S2",
    "S3",
    "S4",
    "S5",
    "S6",
    "S8",
    "S11",
    "S12",
    "S13",
)
DEFERRED_SCENARIOS: tuple[str, ...] = ("S7", "S9", "S10")


@dataclass(frozen=True)
class ScenarioSpecV11:
    scenario_id: str
    title: str
    systems: tuple[str, ...]
    properties: tuple[str, ...]
    search_modes: tuple[str, ...]
    notes: str = ""


SCENARIO_CATALOG_V11: dict[str, ScenarioSpecV11] = {
    "S1": ScenarioSpecV11("S1", "Static existence & baseline exact search", ("pg", "qdrant"), ("P0", "P1a", "P3"), ("exact",)),
    "S2": ScenarioSpecV11("S2", "Single writer + concurrent GET", ("pg", "qdrant"), ("P0", "P7a", "P8"), ()),
    "S3": ScenarioSpecV11("S3", "Filtered search under concurrent updates", ("pg", "qdrant"), ("P3", "P4"), ("exact", "ann")),
    "S4": ScenarioSpecV11("S4", "Delete / leave-filter visibility", ("pg", "qdrant"), ("P0", "P3", "P5"), ("exact", "ann")),
    "S5": ScenarioSpecV11("S5", "Hot-key contention", ("pg", "qdrant"), ("P0", "P2", "P8"), ()),
    "S6": ScenarioSpecV11("S6", "Two-statement app update (Case A/B -> APP-INVARIANT)", ("pg", "qdrant"), ("P0", "P2-APP"), ()),
    "S8": ScenarioSpecV11("S8", "Client-timeout INDET with settle_ns", ("pg",), ("P0", "P8"), ()),
    "S11": ScenarioSpecV11("S11", "Profile sensitivity (PG RC/RR/SER; Qdrant WAIT/NOWAIT)", ("pg", "qdrant"), ("P0", "P3", "P2-APP", "P8"), ("exact", "ann")),
    "S12": ScenarioSpecV11("S12", "ANN negative control (low ef_search / hnsw_ef)", ("pg", "qdrant"), ("P3", "P4"), ("exact", "ann"), "Expect 0 VIOLATION; ANN-MISS/ANN-SHORTFALL only"),
    "S13": ScenarioSpecV11("S13", "Known-bug positive control (Qdrant 1.19.2 vs 1.20.2)", ("qdrant",), ("P3", "P4"), ("exact", "ann"), "Pre-registered #11075 (must+must_not) and #11101"),
}


def build_s13_bug_11075_filter(category: str = "electronics") -> dict[str, Any]:
    """Tạo bộ lọc đối chứng dương cho lỗi thật Qdrant #11075: must + must_not trùng trường có index.

    Trên Qdrant 1.19.2, mệnh đề must_not bị bỏ qua (trả về bản ghi sai lọc -> P3 VIOLATION-R);
    lỗi đã được vá trên bản đối chứng Qdrant 1.20.2 (trả rỗng -> PASS).
    """
    return {
        "must": [{"key": "category", "match": {"value": category}}],
        "must_not": [{"key": "category", "match": {"value": category}}],
    }


def _vec_b64(vec: np.ndarray) -> str:
    """Mã hóa vector float32 sang chuỗi base64 để đóng gói vào outputs của bundle tổng hợp."""
    return base64.b64encode(np.ascontiguousarray(vec, dtype=np.float32).tobytes()).decode("ascii")


def build_s12_synthetic_ann_miss_bundle(
    seed: int = 401,
    n_keys: int = 5,
    dim: int = 16,
    mode: str = "ann",
    drop_top_hit: bool = True,
) -> tuple[list[HistoryRecord], dict[str, Any], dict[str, Any], dict[int, set[int]]]:
    """Sinh bundle S12 tổng hợp tất định minh họa đóng góp C3 (tách sai số ANN khỏi vi phạm nhất quán).

    - Khi mode='ann' và bỏ sót top-1 (drop_top_hit=True): Checker 7 Cổng báo P3=PASS, P4=ANN-MISS (0 lỗi);
      trong khi Baseline B1 báo nhầm 1 lỗi.
    - Khi mode='exact' và bỏ sót top-1: Checker 7 Cổng báo P4=VIOLATION-V/R.
    """
    vectors: dict[str, list[float]] = {}
    meta_map: dict[str, dict[str, Any]] = {}
    records: list[HistoryRecord] = []

    op_id = 1
    t = 1000
    for k in range(1, n_keys + 1):
        wid = k
        vec = generate_versioned_vector(seed, k, wid, dim=dim)
        meta = generate_metadata(seed, k, wid, overrides={"category": "electronics", "is_active": True})
        vectors[str(wid)] = vec.tolist()
        meta_map[str(wid)] = meta
        records.append(
            HistoryRecord(
                run_id="s12-synth",
                config_hash="synth",
                seed=seed,
                scenario_id="S12",
                contract_id="PG-AUTOCOMMIT",
                op_id=op_id,
                client_id=0,
                session_id="pg:1",
                type=OpTypeV11.UPSERT,
                key=k,
                wid=wid,
                inv_ns=t,
                resp_ns=t + 100,
                status=OpStatusV11.OK,
                rowcount=1,
                inputs={"meta": meta},
            )
        )
        op_id += 1
        t += 200

    q_vec = generate_query_vector(seed, query_seq=1, dim=dim)
    dists = [
        (k, cosine_distance_f64(q_vec, np.asarray(vectors[str(k)], dtype=np.float32)))
        for k in range(1, n_keys + 1)
    ]
    dists.sort(key=lambda pair: pair[1])

    top_k = 3
    exact_top_ids = {k for k, _ in dists[:top_k]}
    returned_pairs = dists[1 : top_k + 1] if drop_top_hit else dists[:top_k]

    outputs = [
        {
            "id": k,
            "score": d,
            "vec_b64": _vec_b64(np.asarray(vectors[str(k)], dtype=np.float32)),
            "payload": meta_map[str(k)],
        }
        for k, d in returned_pairs
    ]
    search_op_id = op_id
    records.append(
        HistoryRecord(
            run_id="s12-synth",
            config_hash="synth",
            seed=seed,
            scenario_id="S12",
            contract_id="PG-AUTOCOMMIT",
            op_id=search_op_id,
            client_id=1,
            session_id="pg:2",
            type=OpTypeV11.SEARCH,
            inv_ns=t + 100,
            resp_ns=t + 300,
            status=OpStatusV11.OK,
            inputs={
                "query_seq": 1,
                "filter": {"op": "EQ", "field": "category", "value": "electronics"},
                "k": top_k,
                "mode": mode,
            },
            outputs=outputs,
        )
    )
    values = {"dim": dim, "vectors": vectors, "meta": meta_map, "queries": {"1": q_vec.tolist()}}
    contract = {"contract_id": "PG-AUTOCOMMIT", "semantics": "sync_linearizable", "tau": 2e-4, "tau_score": 1e-4}
    return records, values, contract, {search_op_id: exact_top_ids}
