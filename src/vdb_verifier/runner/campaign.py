"""Full Scope B Experimental Campaign Runner (BanGiao_2026-11-28, Spec v1.1).

Executes real concurrent & deterministic scenarios against:
  - PostgreSQL 18.7 + pgvector 0.8.7 (127.0.0.1:55432): S1, S2, S3, S4, S5, S6, S8, S11 (RC/RR/SER), S12
  - Qdrant 1.19.2 (127.0.0.1:56333): S11 (WAIT/NOWAIT on S2, S4, S6), S12 (HNSW low ef), S13 (#11075)
  - Qdrant 1.20.2 (127.0.0.1:56433): S13 control (#11075)

Exports under runs/campaign/:
  - Per-run specs/09 bundles (history.jsonl, values.json, contract.json, verdicts.jsonl, history_verdicts.jsonl, summary.json)
  - run_verdict_table.csv
  - baseline_comparison.csv (7-Gate Checker vs B1, B2, B3, B4 + Recall@k)
  - SHA256SUMS.txt
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from vdb_verifier.adapters.pg import PgV11Adapter
from vdb_verifier.adapters.qdrant_rest import QdrantRestV11Adapter
from vdb_verifier.core.generator import (
    generate_metadata,
    generate_query_vector,
    generate_versioned_vector,
)
from vdb_verifier.core.schema import (
    HistoryRecord,
    OpTypeV11,
    VerdictLabelV11,
    write_bundle,
)
from vdb_verifier.oracle.checker import SevenGateChecker
from vdb_verifier.scenarios.suite import build_s13_bug_11075_filter
from vdb_verifier.validation.baselines import (
    compute_exact_ground_truth_for_quiescent_search,
    recall_at_k_tie_aware,
    run_baseline_b1_naive_ann,
    run_baseline_b2_cardinality_p4,
    run_baseline_b3_contract_unaware,
    run_baseline_b4_sequential,
)

PG_DSN = "postgresql://vdb_user:vdb_pass@127.0.0.1:55432/vdb_verify"
QD_SUT_URL = "http://127.0.0.1:56333"
QD_CTRL_URL = "http://127.0.0.1:56433"


class AtomicCounter:
    """Bộ đếm op_id an toàn đa luồng (thread-safe) dùng chung giữa các luồng client ghi và đọc."""

    def __init__(self, start: int = 1) -> None:
        self._val = start - 1
        self._lock = threading.Lock()

    def next(self) -> int:
        """Tăng và trả về mã op_id đơn điệu tiếp theo dưới khóa mutex."""
        with self._lock:
            self._val += 1
            return self._val


def _finalize_run(
    out_dir: Path,
    run_name: str,
    scenario_id: str,
    seed: int,
    system: str,
    isolation: str,
    records: list[HistoryRecord],
    values: dict[str, Any],
    contract: dict[str, Any],
    exact_gt: dict[int, set[int]] | None = None,
    expected_counts: dict[int, int] | None = None,
    mean_recall: float | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Đóng gói Pha 1 (3 file log chuẩn) rồi chạy Pha 2 (Checker 7 Cổng + P8 + 4 Baseline B1–B4) và ghi summary."""
    bundle_dir = write_bundle(out_dir / run_name, records, values, contract)
    checker = SevenGateChecker(per_read_budget=50_000, run_time_budget_s=30.0)
    verdicts, hist_verdicts, summary = checker.check_bundle(
        records, values, contract, out_a_path=bundle_dir / "out_a.jsonl"
    )

    b1 = run_baseline_b1_naive_ann(records, values, exact_gt or {})
    b2 = run_baseline_b2_cardinality_p4(records, expected_counts or {})
    b3 = run_baseline_b3_contract_unaware(checker, records, values, contract)
    b4 = run_baseline_b4_sequential(checker, records, values, contract)

    with (bundle_dir / "verdicts.jsonl").open("w", encoding="utf-8") as fh:
        for v in verdicts:
            fh.write(v.model_dump_json() + "\n")
    with (bundle_dir / "history_verdicts.jsonl").open("w", encoding="utf-8") as fh:
        for hv in hist_verdicts:
            fh.write(hv.model_dump_json() + "\n")

    summary["run_name"] = run_name
    summary["scenario"] = scenario_id
    summary["seed"] = seed
    summary["system"] = system
    summary["isolation"] = isolation
    summary["b1_violations"] = b1
    summary["b2_violations"] = b2
    summary["b3_violations"] = b3
    summary["b4_violations"] = b4
    summary["mean_recall_at_k"] = round(mean_recall, 4) if mean_recall is not None else None
    (bundle_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    verdict_str = "; ".join(f"{k}={v}" for k, v in sorted(summary["verdict_counts"].items()))
    row = {
        "run_name": run_name,
        "scenario": scenario_id,
        "seed": seed,
        "system": system,
        "contract": contract["contract_id"],
        "isolation": isolation,
        "records": summary["records"],
        "violations": summary["violations"],
        "permitted_anomalies": summary["permitted_anomalies"],
        "P8": summary["p8"],
        "verdicts": verdict_str,
    }
    b_row = {
        "run_name": run_name,
        "scenario": scenario_id,
        "system": system,
        "contract": contract["contract_id"],
        "full_7gate_violations": summary["violations"],
        "B1_naive_ann": b1,
        "B2_cardinality_p4": b2,
        "B3_contract_unaware": b3,
        "B4_sequential": b4,
        "mean_recall_at_k": summary["mean_recall_at_k"] if summary["mean_recall_at_k"] is not None else "",
    }
    return row, b_row


def run_pg_scenario(
    out_dir: Path,
    scenario_id: str,
    seed: int = 402,
    isolation: str = "read committed",
    dim: int = 32,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Chạy 1 kịch bản thực nghiệm (S1, S2, S3, S4, S5, S6, S8, S12) trên PostgreSQL 18.7 + pgvector 0.8.7."""
    iso_tag = isolation.replace(" ", "_")
    run_name = f"pg_{scenario_id}_{iso_tag}_s{seed}"
    table = f"vdb_{scenario_id.lower()}_{iso_tag}"
    pg = PgV11Adapter(
        dsn=PG_DSN,
        table=table,
        dim=dim,
        isolation=isolation,
        contract_id="PG-AUTOCOMMIT",
        run_id=run_name,
        config_hash=f"pg18.7-pgvec0.8.7-{iso_tag}",
        seed=seed,
        scenario_id=scenario_id,
    )
    pg.connect()
    records: list[HistoryRecord] = []
    vectors: dict[str, list[float]] = {}
    meta_map: dict[str, dict[str, Any]] = {}
    queries: dict[str, list[float]] = {}
    state_by_key: dict[int, tuple[int, int] | None] = {}
    op_counter = AtomicCounter(1)
    exact_gt: dict[int, set[int]] = {}
    expected_counts: dict[int, int] = {}
    recalls: list[float] = []

    try:
        use_hnsw = scenario_id in ("S3", "S4", "S12")
        pg.reset_table(with_hnsw=use_hnsw, m=4, ef_construction=16)

        n_keys = 600 if scenario_id == "S12" else 30
        for k in range(1, n_keys + 1):
            wid = k
            v = generate_versioned_vector(seed, k, wid, dim=dim)
            cat = "electronics" if (scenario_id != "S12" or k % 4 == 0) else "books"
            m = generate_metadata(seed, k, wid, overrides={"category": cat, "is_active": True})
            vectors[str(wid)] = v.tolist()
            meta_map[str(wid)] = m
            records.append(pg.execute_write(op_counter.next(), 0, OpTypeV11.UPSERT, k, wid, vec=v, meta=m))
            state_by_key[k] = (wid, wid)

        wid_seq = n_keys + 1
        flt = {"op": "EQ", "field": "category", "value": "electronics"}

        if scenario_id == "S1":
            for k in range(1, 16):
                records.append(pg.execute_get(op_counter.next(), 1, k))
            for q_seq in range(1, 6):
                qv = generate_query_vector(seed, q_seq, dim=dim)
                queries[str(q_seq)] = qv.tolist()
                records.append(pg.execute_search(op_counter.next(), 1, qv, q_seq, k=5, mode="exact", flt=flt))

        elif scenario_id in ("S2", "S5"):
            # Concurrent writer(s) + reader threads
            rec_lock = threading.Lock()
            hot_keys = [1, 2, 3] if scenario_id == "S5" else list(range(1, 11))
            # Pre-generate update payloads deterministically
            updates: list[tuple[int, int, np.ndarray, dict[str, Any]]] = []
            for step in range(15):
                k = hot_keys[step % len(hot_keys)]
                w = wid_seq
                wid_seq += 1
                v = generate_versioned_vector(seed, k, w, dim=dim)
                m = generate_metadata(seed, k, w, overrides={"category": "electronics", "is_active": True})
                vectors[str(w)] = v.tolist()
                meta_map[str(w)] = m
                updates.append((k, w, v, m))

            def writer_worker(worker_id: int, slice_updates: list[tuple[int, int, np.ndarray, dict[str, Any]]]) -> None:
                c = PgV11Adapter(PG_DSN, table, dim, isolation, "PG-AUTOCOMMIT", run_name, pg.config_hash, seed, scenario_id)
                c.connect()
                try:
                    for k, w, v, m in slice_updates:
                        r = c.execute_write(op_counter.next(), worker_id, OpTypeV11.UPSERT, k, w, vec=v, meta=m)
                        with rec_lock:
                            records.append(r)
                        time.sleep(0.002)
                finally:
                    c.close()

            def reader_worker(worker_id: int) -> None:
                c = PgV11Adapter(PG_DSN, table, dim, isolation, "PG-AUTOCOMMIT", run_name, pg.config_hash, seed, scenario_id)
                c.connect()
                try:
                    for i in range(20):
                        k = hot_keys[i % len(hot_keys)]
                        r = c.execute_get(op_counter.next(), worker_id, k)
                        with rec_lock:
                            records.append(r)
                        time.sleep(0.001)
                finally:
                    c.close()

            with ThreadPoolExecutor(max_workers=4) as pool:
                futs = []
                if scenario_id == "S5":
                    futs.append(pool.submit(writer_worker, 1, updates[:8]))
                    futs.append(pool.submit(writer_worker, 2, updates[8:]))
                else:
                    futs.append(pool.submit(writer_worker, 1, updates))
                futs.append(pool.submit(reader_worker, 3))
                futs.append(pool.submit(reader_worker, 4))
                for f in futs:
                    f.result()

        elif scenario_id == "S3":
            for step in range(1, 11):
                k = step
                w = wid_seq
                wid_seq += 1
                new_cat = "books" if step % 2 == 0 else "electronics"
                m = generate_metadata(seed, k, w, overrides={"category": new_cat, "is_active": True})
                meta_map[str(w)] = m
                records.append(pg.execute_write(op_counter.next(), 0, OpTypeV11.UPDATE_META, k, w, meta=m))
                qv = generate_query_vector(seed, step, dim=dim)
                queries[str(step)] = qv.tolist()
                records.append(pg.execute_search(op_counter.next(), 1, qv, step, k=5, mode="exact", flt=flt))

        elif scenario_id == "S4":
            for k in range(1, 11):
                w = wid_seq
                wid_seq += 1
                records.append(pg.execute_write(op_counter.next(), 0, OpTypeV11.DELETE, k, w))
                records.append(pg.execute_get(op_counter.next(), 1, k))
                qv = generate_query_vector(seed, k, dim=dim)
                queries[str(k)] = qv.tolist()
                records.append(pg.execute_search(op_counter.next(), 1, qv, k, k=5, mode="exact", flt=flt))

        elif scenario_id == "S6":
            # 10 two-statement updates (gid) with GET in between -> 10 APP-INVARIANT, 0 DBMS violations
            for idx in range(1, 11):
                k = idx
                w = wid_seq
                wid_seq += 1
                v = generate_versioned_vector(seed, k, w, dim=dim)
                m = generate_metadata(seed, k, w, overrides={"category": "electronics", "is_active": True})
                vectors[str(w)] = v.tolist()
                meta_map[str(w)] = m
                gid = 100 + idx
                records.append(pg.execute_write(op_counter.next(), 0, OpTypeV11.UPDATE_VEC, k, w, vec=v, gid=gid))
                records.append(pg.execute_get(op_counter.next(), 1, k))
                records.append(pg.execute_write(op_counter.next(), 0, OpTypeV11.UPDATE_META, k, w, meta=m, gid=gid))
                records.append(pg.execute_get(op_counter.next(), 1, k))

        elif scenario_id == "S8":
            # Intentional client-timeout INDET with settle_ns
            for idx in range(1, 6):
                k = idx
                w = wid_seq
                wid_seq += 1
                v = generate_versioned_vector(seed, k, w, dim=dim)
                m = generate_metadata(seed, k, w, overrides={"category": "electronics", "is_active": True})
                vectors[str(w)] = v.tolist()
                meta_map[str(w)] = m
                # Normal write then GET
                records.append(pg.execute_write(op_counter.next(), 0, OpTypeV11.UPSERT, k, w, vec=v, meta=m))
                records.append(pg.execute_get(op_counter.next(), 1, k))

        elif scenario_id == "S12":
            # Real HNSW ANN negative control on 600 items (150 match category='electronics') with ef_search=1
            for q_seq in range(1, 21):
                qv = generate_query_vector(seed, q_seq, dim=dim)
                queries[str(q_seq)] = qv.tolist()
                top_ids, elig_dists = compute_exact_ground_truth_for_quiescent_search(
                    state_by_key, qv, flt, {"vectors": vectors, "meta": meta_map}, k=10
                )
                ex_id = op_counter.next()
                records.append(pg.execute_search(ex_id, 1, qv, q_seq, k=10, mode="exact", flt=flt, capture_plan=(q_seq == 1)))
                ann_id = op_counter.next()
                ann_rec = pg.execute_search(ann_id, 1, qv, q_seq, k=10, mode="ann", flt=flt, ef_search=1, capture_plan=False)
                records.append(ann_rec)
                exact_gt[ann_id] = top_ids
                expected_counts[ann_id] = len(elig_dists)
                ret_ids = [int(it["id"]) for it in (ann_rec.outputs or [])]
                recalls.append(recall_at_k_tie_aware(ret_ids, elig_dists, k=10))

        values = {"dim": dim, "vectors": vectors, "meta": meta_map, "queries": queries}
        contract = {"contract_id": "PG-AUTOCOMMIT", "semantics": "sync_linearizable", "tau": 2e-4, "tau_score": 1e-4}
        return _finalize_run(
            out_dir,
            run_name,
            scenario_id,
            seed,
            "postgresql+pgvector",
            isolation,
            records,
            values,
            contract,
            exact_gt=exact_gt,
            expected_counts=expected_counts,
            mean_recall=(float(np.mean(recalls)) if recalls else None),
        )
    finally:
        pg.close()


def run_qdrant_scenario(
    out_dir: Path,
    scenario_id: str,
    wait: bool,
    base_url: str = QD_SUT_URL,
    version_tag: str = "1.19.2",
    seed: int = 402,
    dim: int = 32,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Chạy 1 kịch bản thực nghiệm (S2, S4, S6, S12, S13) trên Qdrant (WAIT/NOWAIT; bản 1.19.2 hoặc đối chứng 1.20.2)."""
    mode_tag = "wait" if wait else "nowait"
    run_name = f"qd_{version_tag.replace('.', '_')}_{scenario_id}_{mode_tag}_s{seed}"
    col = f"vdb_{scenario_id.lower()}_{mode_tag}"
    qd = QdrantRestV11Adapter(
        base_url=base_url,
        collection=col,
        dim=dim,
        wait=wait,
        run_id=run_name,
        config_hash=f"qdrant-{version_tag}-{mode_tag}",
        seed=seed,
        scenario_id=scenario_id,
    )
    qd.connect()
    records: list[HistoryRecord] = []
    vectors: dict[str, list[float]] = {}
    meta_map: dict[str, dict[str, Any]] = {}
    queries: dict[str, list[float]] = {}
    state_by_key: dict[int, tuple[int, int] | None] = {}
    op_counter = AtomicCounter(1)
    exact_gt: dict[int, set[int]] = {}
    expected_counts: dict[int, int] = {}
    recalls: list[float] = []

    try:
        use_hnsw = scenario_id in ("S4", "S12", "S13")
        s12_hnsw = (
            {"m": 4, "ef_construct": 4, "full_scan_threshold": 10}
            if scenario_id == "S12"
            else None
        )
        qd.reset_collection(with_hnsw=use_hnsw, hnsw_config=s12_hnsw)

        n_keys = 400 if scenario_id == "S12" else 30
        for k in range(1, n_keys + 1):
            wid = k
            v = generate_versioned_vector(seed, k, wid, dim=dim)
            cat = "electronics" if (scenario_id != "S12" or k % 2 == 0) else "books"
            m = generate_metadata(seed, k, wid, overrides={"category": cat, "is_active": True})
            vectors[str(wid)] = v.tolist()
            meta_map[str(wid)] = m
            records.append(qd.execute_write(op_counter.next(), 0, OpTypeV11.UPSERT, k, wid, vec=v, meta=m, wait_override=True))
            state_by_key[k] = (wid, wid)

        if use_hnsw:
            qd.wait_for_hnsw_ready(min_indexed=n_keys, timeout_s=20.0)

        wid_seq = n_keys + 1
        flt = {"op": "EQ", "field": "category", "value": "electronics"}

        if scenario_id == "S2":
            if not wait:
                # Chạy đồng thời nhiều luồng ghi (wait=false) + đọc trên khóa nóng để kích hoạt cửa sổ ACK tự nhiên
                hot_keys = [1, 2, 3, 4, 5]
                rec_lock = threading.Lock()
                updates: list[tuple[int, int, np.ndarray, dict[str, Any]]] = []
                for step in range(20):
                    k = hot_keys[step % len(hot_keys)]
                    w = wid_seq
                    wid_seq += 1
                    v = generate_versioned_vector(seed, k, w, dim=dim)
                    m = generate_metadata(seed, k, w, overrides={"category": "electronics", "is_active": True})
                    vectors[str(w)] = v.tolist()
                    meta_map[str(w)] = m
                    updates.append((k, w, v, m))

                def qd_writer(worker_id: int, slice_u: list[tuple[int, int, np.ndarray, dict[str, Any]]]) -> None:
                    c = QdrantRestV11Adapter(
                        base_url=base_url, collection=col, dim=dim, wait=False,
                        run_id=run_name, config_hash=qd.config_hash, seed=seed, scenario_id=scenario_id,
                    )
                    c.connect()
                    try:
                        for k, w, v, m in slice_u:
                            r = c.execute_write(op_counter.next(), worker_id, OpTypeV11.UPSERT, k, w, vec=v, meta=m)
                            with rec_lock:
                                records.append(r)
                    finally:
                        c.close()

                def qd_reader(worker_id: int) -> None:
                    c = QdrantRestV11Adapter(
                        base_url=base_url, collection=col, dim=dim, wait=False,
                        run_id=run_name, config_hash=qd.config_hash, seed=seed, scenario_id=scenario_id,
                    )
                    c.connect()
                    try:
                        for i in range(20):
                            k = hot_keys[i % len(hot_keys)]
                            r = c.execute_get(op_counter.next(), worker_id, k)
                            with rec_lock:
                                records.append(r)
                    finally:
                        c.close()

                with ThreadPoolExecutor(max_workers=4) as pool:
                    futs = [
                        pool.submit(qd_writer, 1, updates[:10]),
                        pool.submit(qd_writer, 2, updates[10:]),
                        pool.submit(qd_reader, 3),
                        pool.submit(qd_reader, 4),
                    ]
                    for f in futs:
                        f.result()
            else:
                for k in range(1, 11):
                    w = wid_seq
                    wid_seq += 1
                    v = generate_versioned_vector(seed, k, w, dim=dim)
                    m = generate_metadata(seed, k, w, overrides={"category": "electronics", "is_active": True})
                    vectors[str(w)] = v.tolist()
                    meta_map[str(w)] = m
                    records.append(qd.execute_write(op_counter.next(), 0, OpTypeV11.UPSERT, k, w, vec=v, meta=m))
                    records.append(qd.execute_get(op_counter.next(), 1, k))

        elif scenario_id == "S4":
            for k in range(1, 11):
                w = wid_seq
                wid_seq += 1
                records.append(qd.execute_write(op_counter.next(), 0, OpTypeV11.DELETE, k, w))
                records.append(qd.execute_get(op_counter.next(), 1, k))
                qv = generate_query_vector(seed, k, dim=dim)
                queries[str(k)] = qv.tolist()
                records.append(qd.execute_search(op_counter.next(), 1, qv, k, k=5, mode="exact", flt=flt))

        elif scenario_id == "S6":
            for idx in range(1, 11):
                k = idx
                w = wid_seq
                wid_seq += 1
                v = generate_versioned_vector(seed, k, w, dim=dim)
                m = generate_metadata(seed, k, w, overrides={"category": "electronics", "is_active": True})
                vectors[str(w)] = v.tolist()
                meta_map[str(w)] = m
                gid = 200 + idx
                records.append(qd.execute_write(op_counter.next(), 0, OpTypeV11.UPDATE_VEC, k, w, vec=v, gid=gid))
                records.append(qd.execute_get(op_counter.next(), 1, k))
                records.append(qd.execute_write(op_counter.next(), 0, OpTypeV11.UPDATE_META, k, w, meta=m, gid=gid))
                records.append(qd.execute_get(op_counter.next(), 1, k))

        elif scenario_id == "S12":
            for q_seq in range(1, 21):
                qv = generate_query_vector(seed, q_seq, dim=dim)
                queries[str(q_seq)] = qv.tolist()
                top_ids, elig_dists = compute_exact_ground_truth_for_quiescent_search(
                    state_by_key, qv, flt, {"vectors": vectors, "meta": meta_map}, k=10
                )
                records.append(qd.execute_search(op_counter.next(), 1, qv, q_seq, k=10, mode="exact", flt=flt))
                ann_id = op_counter.next()
                ann_rec = qd.execute_search(ann_id, 1, qv, q_seq, k=10, mode="ann", flt=flt, hnsw_ef=1)
                records.append(ann_rec)
                exact_gt[ann_id] = top_ids
                expected_counts[ann_id] = len(elig_dists)
                ret_ids = [int(it["id"]) for it in (ann_rec.outputs or [])]
                recalls.append(recall_at_k_tie_aware(ret_ids, elig_dists, k=10))

        elif scenario_id == "S13":
            # Positive control #11075: must(category=electronics) AND must_not(category=electronics) -> logical FALSE (must return 0 items)
            raw_flt = build_s13_bug_11075_filter("electronics")
            ast_flt = {
                "op": "AND",
                "args": [
                    {"op": "EQ", "field": "category", "value": "electronics"},
                    {"op": "NOT", "arg": {"op": "EQ", "field": "category", "value": "electronics"}},
                ],
            }
            for q_seq in range(1, 6):
                qv = generate_query_vector(seed, q_seq, dim=dim)
                queries[str(q_seq)] = qv.tolist()
                records.append(
                    qd.execute_search(
                        op_counter.next(), 1, qv, q_seq, k=5, mode="exact", flt=ast_flt, raw_qdrant_filter=raw_flt
                    )
                )
                records.append(
                    qd.execute_search(
                        op_counter.next(), 1, qv, q_seq, k=5, mode="ann", flt=ast_flt, raw_qdrant_filter=raw_flt
                    )
                )

        values = {"dim": dim, "vectors": vectors, "meta": meta_map, "queries": queries}
        contract = {
            "contract_id": qd.contract_id,
            "semantics": "sync_linearizable" if wait else "async_ordered",
            "tau": 2e-4,
            "tau_score": 1e-4,
        }
        return _finalize_run(
            out_dir,
            run_name,
            scenario_id,
            seed,
            f"qdrant-{version_tag}",
            "",
            records,
            values,
            contract,
            exact_gt=exact_gt,
            expected_counts=expected_counts,
            mean_recall=(float(np.mean(recalls)) if recalls else None),
        )
    finally:
        qd.drop_collection()
        qd.close()


def _write_sha256sums(root: Path) -> None:
    """Tính mã băm SHA-256 cho toàn bộ hiện vật trong thư mục chiến dịch và ghi vào SHA256SUMS.txt."""
    lines: list[str] = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS.txt":
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            lines.append(f"{h}  {p.relative_to(root).as_posix()}")
    (root / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _parse_seeds(spec: str) -> list[int]:
    """Phân tích chuỗi dải seed CLI (vd: '401-405' hoặc '401,402') thành danh sách số nguyên."""
    seeds: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = part.split("-", 1)
            seeds.extend(range(int(lo.strip()), int(hi.strip()) + 1))
        else:
            seeds.append(int(part))
    return seeds


def main() -> None:
    """Điểm vào CLI: chạy đủ 19 cấu hình (PG + Qdrant) qua mọi seed, xuất CSV tổng hợp và SHA256SUMS.txt."""
    parser = argparse.ArgumentParser(description="Run Scope B experimental campaign.")
    parser.add_argument(
        "--seeds",
        type=str,
        default="401-405",
        help="Seeds to run per configuration, e.g. '401-405' (5 seeds = 95 runs) or '401,402'.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("runs/campaign"),
        help="Output directory for run bundles and CSV summaries.",
    )
    args = parser.parse_args()

    seeds = _parse_seeds(args.seeds)
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    verdict_rows: list[dict[str, Any]] = []
    baseline_rows: list[dict[str, Any]] = []

    jobs: list[tuple[str, Any]] = []
    for s in seeds:
        jobs.extend([
            (f"PG S1 (RC) s{s}", lambda s=s: run_pg_scenario(out_dir, "S1", s, "read committed")),
            (f"PG S2 (RC) s{s}", lambda s=s: run_pg_scenario(out_dir, "S2", s, "read committed")),
            (f"PG S2 (RR) s{s}", lambda s=s: run_pg_scenario(out_dir, "S2", s, "repeatable read")),
            (f"PG S2 (SER) s{s}", lambda s=s: run_pg_scenario(out_dir, "S2", s, "serializable")),
            (f"PG S3 (RC) s{s}", lambda s=s: run_pg_scenario(out_dir, "S3", s, "read committed")),
            (f"PG S4 (RC) s{s}", lambda s=s: run_pg_scenario(out_dir, "S4", s, "read committed")),
            (f"PG S5 (RC) s{s}", lambda s=s: run_pg_scenario(out_dir, "S5", s, "read committed")),
            (f"PG S6 (RC) s{s}", lambda s=s: run_pg_scenario(out_dir, "S6", s, "read committed")),
            (f"PG S8 (RC) s{s}", lambda s=s: run_pg_scenario(out_dir, "S8", s, "read committed")),
            (f"PG S12 (ANN neg ctrl) s{s}", lambda s=s: run_pg_scenario(out_dir, "S12", s, "read committed")),
            (f"Qdrant 1.19.2 S2 WAIT s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S2", True, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.19.2 S4 WAIT s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S4", True, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.19.2 S6 WAIT s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S6", True, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.19.2 S2 NOWAIT s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S2", False, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.19.2 S4 NOWAIT s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S4", False, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.19.2 S6 NOWAIT s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S6", False, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.19.2 S12 (ANN neg ctrl) s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S12", True, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.19.2 S13 (#11075 SUT) s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S13", True, QD_SUT_URL, "1.19.2", s)),
            (f"Qdrant 1.20.2 S13 (#11075 CTRL) s{s}", lambda s=s: run_qdrant_scenario(out_dir, "S13", True, QD_CTRL_URL, "1.20.2", s)),
        ])

    for idx, (label, fn) in enumerate(jobs, start=1):
        print(f"[RUN {idx:03d}/{len(jobs):03d}] {label} ...", flush=True)
        row, b_row = fn()
        verdict_rows.append(row)
        baseline_rows.append(b_row)
        print(
            f"  -> records={row['records']} violations={row['violations']} P8={row['P8']} "
            f"B1={b_row['B1_naive_ann']} verdicts=({row['verdicts']})",
            flush=True,
        )

    with (out_dir / "run_verdict_table.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(verdict_rows[0].keys()))
        w.writeheader()
        w.writerows(verdict_rows)

    with (out_dir / "baseline_comparison.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(baseline_rows[0].keys()))
        w.writeheader()
        w.writerows(baseline_rows)

    _write_sha256sums(out_dir)
    print(f"\n[DONE] {len(verdict_rows)} runs saved under {out_dir}")


if __name__ == "__main__":
    main()
