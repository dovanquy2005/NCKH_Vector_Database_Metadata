"""Live end-to-end Spec v1.1 runner for PostgreSQL 18.7+pgvector 0.8.7 & Qdrant 1.19.2.

Runs real operations against Docker containers, persists specs/09 bundles + 7-gate verdicts
under runs/live_v11_demo/, and prints a human-readable trace.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from vdb_verifier.adapters.pg_v11 import PgV11Adapter
from vdb_verifier.adapters.qdrant_rest_v11 import QdrantRestV11Adapter
from vdb_verifier.core.generator_v11 import (
    generate_metadata,
    generate_query_vector,
    generate_versioned_vector,
)
from vdb_verifier.core.schema_v11 import (
    HistoryRecord,
    OpTypeV11,
    write_bundle,
)
from vdb_verifier.oracle.checker_v11 import SevenGateChecker
from vdb_verifier.validation.baselines_v11 import (
    compute_exact_ground_truth_for_quiescent_search,
    recall_at_k_tie_aware,
    run_baseline_b1_naive_ann,
)


def _save_verdicts(out_dir: Path, verdicts: list[Any], hist_verdicts: list[Any], summary: dict[str, Any]) -> None:
    with (out_dir / "verdicts.jsonl").open("w", encoding="utf-8") as fh:
        for v in verdicts:
            fh.write(v.model_dump_json() + "\n")
    with (out_dir / "history_verdicts.jsonl").open("w", encoding="utf-8") as fh:
        for hv in hist_verdicts:
            fh.write(hv.model_dump_json() + "\n")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def run_pg_live(out_root: Path, seed: int = 401, dim: int = 32, n_keys: int = 200) -> dict[str, Any]:
    """Run real PG 18.7 + pgvector 0.8.7: S1/S6 (APP-INVARIANT) + S12 (Exact vs ANN)."""
    pg = PgV11Adapter(
        dsn="postgresql://vdb_user:vdb_pass@127.0.0.1:55432/vdb_verify",
        table="vdb_live_v11",
        dim=dim,
        isolation="read committed",
        contract_id="PG-AUTOCOMMIT",
        run_id="live-pg-v11",
        config_hash="pg18.7-pgvec0.8.7",
        seed=seed,
        scenario_id="S6+S12",
    )
    pg.connect()
    try:
        req_cfg = pg.read_required_config()
        pg.reset_table(with_hnsw=True, m=4, ef_construction=16)

        records: list[HistoryRecord] = []
        vectors: dict[str, list[float]] = {}
        meta_map: dict[str, dict[str, Any]] = {}
        queries: dict[str, list[float]] = {}
        state_by_key: dict[int, tuple[int, int] | None] = {}

        op_id = 1
        # 1. Load n_keys items
        for k in range(1, n_keys + 1):
            wid = k
            v = generate_versioned_vector(seed, k, wid, dim=dim)
            m = generate_metadata(seed, k, wid, overrides={"category": "electronics", "is_active": True})
            vectors[str(wid)] = v.tolist()
            meta_map[str(wid)] = m
            records.append(pg.execute_write(op_id, 0, OpTypeV11.UPSERT, k, wid, vec=v, meta=m))
            state_by_key[k] = (wid, wid)
            op_id += 1

        # 2. S6: Two-statement app update on key=1 (gid=100) with GET in between -> APP-INVARIANT
        v1_old = np.asarray(vectors["1"], dtype=np.float32)
        wid_new = n_keys + 1
        v1_new = generate_versioned_vector(seed, 1, wid_new, existing_vectors=[v1_old], dim=dim)
        m1_new = generate_metadata(seed, 1, wid_new, overrides={"category": "electronics", "is_active": True})
        vectors[str(wid_new)] = v1_new.tolist()
        meta_map[str(wid_new)] = m1_new

        records.append(pg.execute_write(op_id, 0, OpTypeV11.UPDATE_VEC, 1, wid_new, vec=v1_new, gid=100))
        op_id += 1
        s6_get_op_id = op_id
        records.append(pg.execute_get(op_id, 1, 1))
        op_id += 1
        records.append(pg.execute_write(op_id, 0, OpTypeV11.UPDATE_META, 1, wid_new, meta=m1_new, gid=100))
        state_by_key[1] = (wid_new, wid_new)
        op_id += 1

        # 3. Normal GET on key=2 -> PASS
        normal_get_op_id = op_id
        records.append(pg.execute_get(op_id, 1, 2))
        op_id += 1

        # 4. S12: 5 Exact searches + 5 ANN searches (ef_search=1 to induce real HNSW misses)
        flt = {"op": "EQ", "field": "category", "value": "electronics"}
        exact_gt: dict[int, set[int]] = {}
        recalls: list[float] = []
        for q_seq in range(1, 6):
            qv = generate_query_vector(seed, q_seq, dim=dim)
            queries[str(q_seq)] = qv.tolist()
            top_ids, elig_dists = compute_exact_ground_truth_for_quiescent_search(
                state_by_key, qv, flt, {"vectors": vectors, "meta": meta_map}, k=10
            )
            # Exact search (with EXPLAIN Gate 0c)
            records.append(pg.execute_search(op_id, 1, qv, q_seq, k=10, mode="exact", flt=flt, capture_plan=True))
            op_id += 1
            # ANN search with very low ef_search=1
            ann_rec = pg.execute_search(op_id, 1, qv, q_seq, k=10, mode="ann", flt=flt, ef_search=1, capture_plan=False)
            records.append(ann_rec)
            exact_gt[op_id] = top_ids
            ret_ids = [int(it["id"]) for it in (ann_rec.outputs or [])]
            recalls.append(recall_at_k_tie_aware(ret_ids, elig_dists, k=10))
            op_id += 1

        values = {"dim": dim, "vectors": vectors, "meta": meta_map, "queries": queries}
        contract = {"contract_id": "PG-AUTOCOMMIT", "semantics": "sync_linearizable", "tau": 2e-4, "tau_score": 1e-4}
        bundle_dir = write_bundle(out_root / "pg_18_7", records, values, contract)

        checker = SevenGateChecker()
        verdicts, hist_verdicts, summary = checker.check_bundle(records, values, contract)
        b1_false_alarms = run_baseline_b1_naive_ann(records, values, exact_gt)
        summary["required_config"] = req_cfg
        summary["b1_naive_ann_false_alarms"] = b1_false_alarms
        summary["mean_ann_recall_at_5"] = round(float(np.mean(recalls)), 4)
        summary["s6_get_op_id"] = s6_get_op_id
        summary["normal_get_op_id"] = normal_get_op_id
        _save_verdicts(bundle_dir, verdicts, hist_verdicts, summary)
        return summary
    finally:
        pg.close()


def run_qdrant_live(out_root: Path, wait: bool, seed: int = 402, dim: int = 32, n_keys: int = 30) -> dict[str, Any]:
    """Run real Qdrant 1.19.2 (QD-1NODE-WAIT or QD-1NODE-NOWAIT) with HNSW + Exact."""
    col = f"vdb_live_{'wait' if wait else 'nowait'}"
    qd = QdrantRestV11Adapter(
        base_url="http://127.0.0.1:56333",
        collection=col,
        dim=dim,
        wait=wait,
        run_id=f"live-qd-{'wait' if wait else 'nowait'}",
        config_hash="qdrant-1.19.2",
        seed=seed,
        scenario_id="S11+S12",
    )
    qd.connect()
    try:
        qd.reset_collection(with_hnsw=True)
        records: list[HistoryRecord] = []
        vectors: dict[str, list[float]] = {}
        meta_map: dict[str, dict[str, Any]] = {}
        queries: dict[str, list[float]] = {}
        state_by_key: dict[int, tuple[int, int] | None] = {}

        op_id = 1
        # Initial load always wait=true (D-013)
        for k in range(1, n_keys + 1):
            wid = k
            v = generate_versioned_vector(seed, k, wid, dim=dim)
            m = generate_metadata(seed, k, wid, overrides={"category": "books", "is_active": True})
            vectors[str(wid)] = v.tolist()
            meta_map[str(wid)] = m
            records.append(qd.execute_write(op_id, 0, OpTypeV11.UPSERT, k, wid, vec=v, meta=m, wait_override=True))
            state_by_key[k] = (wid, wid)
            op_id += 1

        hnsw_info = qd.wait_for_hnsw_ready(min_indexed=n_keys, timeout_s=15.0)

        # Update key=1 using profile's wait flag (OK if wait=True, ACK if wait=False)
        v1_old = np.asarray(vectors["1"], dtype=np.float32)
        wid_new = n_keys + 1
        v1_new = generate_versioned_vector(seed, 1, wid_new, existing_vectors=[v1_old], dim=dim)
        m1_new = generate_metadata(seed, 1, wid_new, overrides={"category": "books", "is_active": True})
        vectors[str(wid_new)] = v1_new.tolist()
        meta_map[str(wid_new)] = m1_new
        records.append(qd.execute_write(op_id, 0, OpTypeV11.UPSERT, 1, wid_new, vec=v1_new, meta=m1_new))
        state_by_key[1] = (wid_new, wid_new)
        op_id += 1

        # GET key=1 immediately
        records.append(qd.execute_get(op_id, 1, 1))
        op_id += 1

        # Exact + ANN search (hnsw_ef=4)
        flt = {"op": "EQ", "field": "category", "value": "books"}
        for q_seq in range(1, 4):
            qv = generate_query_vector(seed, q_seq, dim=dim)
            queries[str(q_seq)] = qv.tolist()
            records.append(qd.execute_search(op_id, 1, qv, q_seq, k=5, mode="exact", flt=flt))
            op_id += 1
            records.append(qd.execute_search(op_id, 1, qv, q_seq, k=5, mode="ann", flt=flt, hnsw_ef=4))
            op_id += 1

        values = {"dim": dim, "vectors": vectors, "meta": meta_map, "queries": queries}
        contract = {
            "contract_id": qd.contract_id,
            "semantics": "sync_linearizable" if wait else "async_ordered",
            "tau": 2e-4,
            "tau_score": 1e-4,
        }
        tag = "qdrant_1_19_2_wait" if wait else "qdrant_1_19_2_nowait"
        bundle_dir = write_bundle(out_root / tag, records, values, contract)

        checker = SevenGateChecker()
        verdicts, hist_verdicts, summary = checker.check_bundle(records, values, contract)
        summary["indexed_vectors_count"] = hnsw_info.get("indexed_vectors_count")
        summary["collection_status"] = hnsw_info.get("status")
        _save_verdicts(bundle_dir, verdicts, hist_verdicts, summary)
        return summary
    finally:
        qd.drop_collection()
        qd.close()


def main() -> None:
    out_root = Path("runs/live_v11_demo")
    out_root.mkdir(parents=True, exist_ok=True)
    print("=== 1) PostgreSQL 18.7 + pgvector 0.8.7 (S6 + S12) ===")
    pg_sum = run_pg_live(out_root)
    print(json.dumps(pg_sum, indent=2))

    print("\n=== 2) Qdrant 1.19.2 — QD-1NODE-WAIT ===")
    qd_wait_sum = run_qdrant_live(out_root, wait=True)
    print(json.dumps(qd_wait_sum, indent=2))

    print("\n=== 3) Qdrant 1.19.2 — QD-1NODE-NOWAIT ===")
    qd_nowait_sum = run_qdrant_live(out_root, wait=False)
    print(json.dumps(qd_nowait_sum, indent=2))


if __name__ == "__main__":
    main()
