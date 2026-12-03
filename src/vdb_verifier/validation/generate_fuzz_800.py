"""Deterministic 800-bundle fuzz generator for Gate G2 differential testing (Model A <-> Model B).

Generates 800 hidden specs/09 bundles under `runs/fuzz_800_hidden/` (3 files each:
contract.json, values.json, history.jsonl) with bounded concurrency (|May \\ Must| <= 6)
so brute-force Model B evaluates them without UNKNOWN, while aggressively stressing:
  - sync_linearizable (PG-AUTOCOMMIT) & async_ordered (QD-ASYNC-WAITF)
  - UPSERT, INSERT (PG), UPDATE_VECTOR, UPDATE_META, DELETE
  - OK, FAIL, INDET (with/without settle_ns), ACK + opid, retry_of sharing wid
  - GET and SEARCH with simple & compound filters (eq, in, between, and, or, not)
  - Boundary cosine-distance ties within tau = 2e-4

Zero external dependencies (Python 3.11+ standard library only).
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any

PG_CONTRACT = {
    "contract_id": "PG-AUTOCOMMIT",
    "semantics": "sync_linearizable",
    "tau": 0.0002,
    "tau_score": 0.0001,
}
QD_CONTRACT = {
    "contract_id": "QD-ASYNC-WAITF",
    "semantics": "async_ordered",
    "tau": 0.0002,
    "tau_score": 0.0001,
}

CATEGORIES = ("books", "music", "electronics", "games")
BRANDS = ("Alpha", "Beta", "Gamma", "Delta")


def _unit_vec_2d(rng: random.Random, near_tie: bool = False) -> list[float]:
    if near_tie:
        # Place vector near angle where cos(theta) ~= 0.8 (distance ~= 0.2 +/- 1e-4)
        x = 0.8 + rng.uniform(-0.00018, 0.00018)
        y = math.sqrt(max(0.0, 1.0 - x * x))
        return [round(x, 12), round(y, 12)]
    theta = rng.uniform(0.0, math.tau)
    return [round(math.cos(theta), 12), round(math.sin(theta), 12)]


def _rand_meta(rng: random.Random, wid: int) -> dict[str, Any]:
    return {
        "category": rng.choice(CATEGORIES),
        "brand": rng.choice(BRANDS),
        "price": rng.choice([25, 50, 75, 100, 125, 150, 200]),
        "is_active": rng.random() < 0.75,
        "batch_id": 0,
        "m_wid": wid,
    }


def _rand_filter(rng: random.Random) -> dict[str, Any] | None:
    choice = rng.randint(0, 5)
    if choice == 0:
        return None
    if choice == 1:
        return {"op": "eq", "field": "category", "value": rng.choice(CATEGORIES)}
    if choice == 2:
        vals = rng.sample(CATEGORIES, k=2)
        return {"op": "in", "field": "category", "values": vals}
    if choice == 3:
        lo = rng.choice([25, 50, 75])
        hi = lo + rng.choice([50, 75, 100])
        return {"op": "between", "field": "price", "lo": lo, "hi": hi}
    if choice == 4:
        return {
            "op": "and",
            "args": [
                {"op": "eq", "field": "category", "value": rng.choice(CATEGORIES)},
                {"op": "not", "arg": {"op": "eq", "field": "brand", "value": rng.choice(BRANDS)}},
            ],
        }
    return {
        "op": "or",
        "args": [
            {"op": "eq", "field": "category", "value": rng.choice(CATEGORIES)},
            {"op": "between", "field": "price", "lo": 50, "hi": 125},
        ],
    }


def generate_one_bundle(idx: int, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    is_async = (idx % 8) >= 5  # ~37.5% async_ordered, ~62.5% sync_linearizable
    contract = dict(QD_CONTRACT if is_async else PG_CONTRACT)
    cid = contract["contract_id"]
    sid = f"FUZZ{idx:03d}"
    n_keys = rng.randint(2, 4)
    near_tie_mode = (idx % 4 == 0)

    vectors: dict[str, list[float]] = {}
    meta_map: dict[str, dict[str, Any]] = {}
    queries: dict[str, list[float]] = {}
    records: list[dict[str, Any]] = []

    op_id = 0
    wid_seq = 0
    q_seq = 0
    opid_seq = 0
    t = 10

    # Generate 2-3 temporal epochs separated by clean gaps so |May \ Must| stays <= 6
    n_epochs = rng.randint(2, 3)
    for epoch in range(n_epochs):
        epoch_start = t
        # 2-4 writes in this epoch (potentially overlapping within the epoch)
        n_writes = rng.randint(2, 4)
        last_indet_by_key: dict[int, tuple[int, int]] = {}  # key -> (op_id, wid)
        epoch_max_end = epoch_start

        for _ in range(n_writes):
            op_id += 1
            key = rng.randint(1, n_keys)
            client = rng.randint(0, 2)

            # Decide whether this is a retry of a previous INDET write on the same key
            retry_of: int | None = None
            if not is_async and key in last_indet_by_key and rng.random() < 0.35:
                retry_of, wid = last_indet_by_key.pop(key)
                wtype = "UPSERT"
            else:
                wid_seq += 1
                wid = wid_seq
                if is_async:
                    wtype = rng.choice(["UPSERT", "UPDATE_VECTOR", "UPDATE_META", "DELETE"])
                else:
                    wtype = rng.choice(["UPSERT", "INSERT", "UPDATE_VECTOR", "UPDATE_META", "DELETE"])
                if wtype in ("UPSERT", "INSERT", "UPDATE_VECTOR"):
                    vectors[str(wid)] = _unit_vec_2d(rng, near_tie=near_tie_mode)
                if wtype in ("UPSERT", "INSERT", "UPDATE_META"):
                    meta_map[str(wid)] = _rand_meta(rng, wid)

            inv_ns = epoch_start + rng.randint(0, 15)
            resp_ns = inv_ns + rng.randint(8, 25)
            epoch_max_end = max(epoch_max_end, resp_ns)

            settle_ns: int | None = None
            opid: int | None = None
            rowcount: int | None = None

            if is_async:
                r = rng.random()
                if r < 0.60:
                    status = "ACK"
                    opid_seq += 1
                    opid = opid_seq
                elif r < 0.85:
                    status = "OK"
                    opid_seq += 1
                    opid = opid_seq
                elif r < 0.93:
                    status = "FAIL"
                else:
                    status = "INDET"
            else:
                r = rng.random()
                if retry_of is not None or r < 0.72:
                    status = "OK"
                elif r < 0.85:
                    status = "FAIL"
                else:
                    status = "INDET"
                    if rng.random() < 0.65:
                        settle_ns = resp_ns + rng.randint(3, 12)
                        epoch_max_end = max(epoch_max_end, settle_ns)
                    if wtype == "UPSERT":
                        last_indet_by_key[key] = (op_id, wid)

            records.append(
                {
                    "run_id": sid.lower(),
                    "config_hash": "fuzz",
                    "seed": idx,
                    "scenario_id": sid,
                    "contract_id": cid,
                    "op_id": op_id,
                    "client_id": client,
                    "session_id": f"s{client}",
                    "type": wtype,
                    "key": key,
                    "wid": wid,
                    "gid": None,
                    "inv_ns": inv_ns,
                    "resp_ns": resp_ns,
                    "status": status,
                    "error": None,
                    "opid": opid,
                    "collection": "c" if is_async else None,
                    "shard": 0 if is_async else None,
                    "settle_ns": settle_ns,
                    "retry_of": retry_of,
                    "backend_pid": None,
                    "rowcount": rowcount,
                    "inputs": {},
                    "outputs": None,
                    "plan": None,
                    "txn_id": None,
                }
            )

        # 2-4 reads (some overlapping this epoch, some right after)
        n_reads = rng.randint(2, 4)
        for j in range(n_reads):
            op_id += 1
            client = rng.randint(3, 5)
            is_search = (j == n_reads - 1) or (rng.random() < 0.4)
            if rng.random() < 0.5:
                # Concurrent with epoch writes
                inv_ns = epoch_start + rng.randint(5, 22)
            else:
                # Quiescent right after epoch writes
                inv_ns = epoch_max_end + rng.randint(2, 10)
            resp_ns = inv_ns + rng.randint(5, 15)
            epoch_max_end = max(epoch_max_end, resp_ns)

            if is_search:
                q_seq += 1
                queries[str(q_seq)] = [1.0, 0.0] if near_tie_mode else _unit_vec_2d(rng)
                records.append(
                    {
                        "run_id": sid.lower(),
                        "config_hash": "fuzz",
                        "seed": idx,
                        "scenario_id": sid,
                        "contract_id": cid,
                        "op_id": op_id,
                        "client_id": client,
                        "session_id": f"s{client}",
                        "type": "SEARCH",
                        "key": None,
                        "wid": None,
                        "gid": None,
                        "inv_ns": inv_ns,
                        "resp_ns": resp_ns,
                        "status": "OK",
                        "error": None,
                        "opid": None,
                        "collection": "c" if is_async else None,
                        "shard": 0 if is_async else None,
                        "settle_ns": None,
                        "retry_of": None,
                        "backend_pid": None,
                        "rowcount": None,
                        "inputs": {
                            "query_seq": q_seq,
                            "filter": _rand_filter(rng),
                            "k": rng.randint(1, n_keys),
                            "mode": "exact",
                        },
                        "outputs": None,
                        "plan": None,
                        "txn_id": None,
                    }
                )
            else:
                records.append(
                    {
                        "run_id": sid.lower(),
                        "config_hash": "fuzz",
                        "seed": idx,
                        "scenario_id": sid,
                        "contract_id": cid,
                        "op_id": op_id,
                        "client_id": client,
                        "session_id": f"s{client}",
                        "type": "GET",
                        "key": rng.randint(1, n_keys),
                        "wid": None,
                        "gid": None,
                        "inv_ns": inv_ns,
                        "resp_ns": resp_ns,
                        "status": "OK",
                        "error": None,
                        "opid": None,
                        "collection": "c" if is_async else None,
                        "shard": 0 if is_async else None,
                        "settle_ns": None,
                        "retry_of": None,
                        "backend_pid": None,
                        "rowcount": None,
                        "inputs": {},
                        "outputs": None,
                        "plan": None,
                        "txn_id": None,
                    }
                )

        # Clean temporal gap before next epoch
        t = epoch_max_end + 20

    values = {"dim": 2, "vectors": vectors, "meta": meta_map, "queries": queries}
    return contract, values, records


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 800 hidden fuzz bundles for Gate G2.")
    parser.add_argument("--count", type=int, default=800, help="Number of fuzz bundles (default: 800).")
    parser.add_argument("--seed", type=int, default=20261202, help="Master RNG seed.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("handoff_G0-5/TestCase/differential_800_tests"),
        help="Output directory for generated bundles.",
    )
    args = parser.parse_args()

    rng = random.Random(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    total_ops = 0
    total_reads = 0
    async_cnt = 0
    sync_cnt = 0

    for i in range(1, args.count + 1):
        contract, values, records = generate_one_bundle(i, rng)
        if contract["semantics"] == "async_ordered":
            async_cnt += 1
            tag = "async"
        else:
            sync_cnt += 1
            tag = "sync"
        total_ops += len(records)
        total_reads += sum(1 for r in records if r["type"] in ("GET", "SEARCH"))

        bdir = args.out_dir / f"D{i:03d}_{tag}"
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "contract.json").write_text(json.dumps(contract, ensure_ascii=False) + "\n", encoding="utf-8")
        (bdir / "values.json").write_text(json.dumps(values, ensure_ascii=False) + "\n", encoding="utf-8")
        (bdir / "history.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
            encoding="utf-8",
        )

    print(f"[DONE] Generated {args.count} fuzz bundles in {args.out_dir}")
    print(f"  sync_linearizable : {sync_cnt}")
    print(f"  async_ordered     : {async_cnt}")
    print(f"  total operations  : {total_ops}")
    print(f"  total read ops    : {total_reads} (GET + SEARCH)")


if __name__ == "__main__":
    main()
