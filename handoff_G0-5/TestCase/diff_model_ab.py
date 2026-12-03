"""Differential comparison tool for Gate G2 / Task F (Teammate 3).

Runs `python -m refmodel_a` and `python -m refmodel_b` on one bundle or a directory
of bundles (specs/09 format), compares every read observation line-by-line, and
optionally checks against `expected.jsonl` when present.

Zero external dependencies (Python 3.11+ standard library only).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def _load_jsonl(path: Path) -> dict[int, dict[str, Any]]:
    rows: dict[int, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            rows[int(obj["op_id"])] = obj
    return rows


def _norm_states(states: list[Any] | None) -> list[Any] | None:
    if states is None:
        return None
    return sorted(states, key=lambda s: (-1, -1) if s is None else (s[0], s[1]))


def _norm_int_list(vals: list[int] | None) -> list[int] | None:
    if vals is None:
        return None
    return sorted(int(x) for x in vals)


def _compare_pair(op_id: int, a: dict[str, Any], b: dict[str, Any], label_a: str, label_b: str) -> str | None:
    st_a, st_b = a.get("status"), b.get("status")
    if st_a == "UNKNOWN" or st_b == "UNKNOWN":
        return None  # Valid budget/size limit -> not a semantic disagreement
    if st_a != st_b:
        return f"op_id={op_id}: status mismatch ({label_a}={st_a}, {label_b}={st_b})"
    if st_a != "OK":
        return None

    kind = a.get("kind") or b.get("kind")
    if kind == "GET":
        for field in ("admissible", "strict_admissible", "reference_admissible"):
            if field in a and field in b:
                va, vb = _norm_states(a.get(field)), _norm_states(b.get(field))
                if va != vb:
                    return f"op_id={op_id} GET.{field}: {label_a}={va} != {label_b}={vb}"
    elif kind == "SEARCH":
        for field in ("poss_elig", "def_elig", "must_in"):
            if field in a and field in b:
                va, vb = _norm_int_list(a.get(field)), _norm_int_list(b.get(field))
                if va != vb:
                    return f"op_id={op_id} SEARCH.{field}: {label_a}={va} != {label_b}={vb}"
        if "n_min" in a and "n_min" in b and a["n_min"] != b["n_min"]:
            return f"op_id={op_id} SEARCH.n_min: {label_a}={a['n_min']} != {label_b}={b['n_min']}"
    return None


def _run_model(module_name: str, bundle_dir: Path, out_path: Path, budget: int) -> None:
    cmd = [
        sys.executable,
        "-m",
        module_name,
        "--bundle",
        str(bundle_dir),
        "--out",
        str(out_path),
        "--budget",
        str(budget),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({' '.join(cmd)}):\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
        )


def _discover_bundles(root: Path) -> list[Path]:
    if (root / "history.jsonl").is_file():
        return [root]
    return sorted(p.parent for p in root.rglob("history.jsonl"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare refmodel_a vs refmodel_b (specs/09).")
    parser.add_argument("--bundles", required=True, help="Single bundle dir or parent dir containing bundles.")
    parser.add_argument("--model-a", default="refmodel_a", help="Python module for Model A (default: refmodel_a).")
    parser.add_argument("--model-b", default="refmodel_b", help="Python module for Model B (default: refmodel_b).")
    parser.add_argument("--budget", type=int, default=1_000_000, help="Per-read budget passed to both models.")
    args = parser.parse_args()

    bundles = _discover_bundles(Path(args.bundles))
    if not bundles:
        print(f"[ERROR] No bundles (history.jsonl) found under {args.bundles}")
        return 2

    total_ops = 0
    total_unknown = 0
    mismatches: list[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, bdir in enumerate(bundles, start=1):
            out_a = tmp_dir / f"{idx}_a.jsonl"
            out_b = tmp_dir / f"{idx}_b.jsonl"
            _run_model(args.model_a, bdir, out_a, args.budget)
            _run_model(args.model_b, bdir, out_b, args.budget)

            rows_a = _load_jsonl(out_a)
            rows_b = _load_jsonl(out_b)
            exp_path = bdir / "expected.jsonl"
            rows_exp = _load_jsonl(exp_path) if exp_path.is_file() else None

            all_ids = sorted(set(rows_a) | set(rows_b))
            b_mis = 0
            for op_id in all_ids:
                total_ops += 1
                ra, rb = rows_a.get(op_id), rows_b.get(op_id)
                if ra is None or rb is None:
                    msg = f"[{bdir.name}] op_id={op_id}: missing output (A={ra is not None}, B={rb is not None})"
                    mismatches.append(msg)
                    b_mis += 1
                    continue
                if ra.get("status") == "UNKNOWN" or rb.get("status") == "UNKNOWN":
                    total_unknown += 1
                err = _compare_pair(op_id, ra, rb, "A", "B")
                if err:
                    mismatches.append(f"[{bdir.name}] {err}")
                    b_mis += 1
                if rows_exp is not None and op_id in rows_exp:
                    for tag, r in (("A", ra), ("B", rb)):
                        e_err = _compare_pair(op_id, r, rows_exp[op_id], tag, "EXPECTED")
                        if e_err:
                            mismatches.append(f"[{bdir.name}] {e_err}")
                            b_mis += 1

            status = "OK" if b_mis == 0 else f"MISMATCH ({b_mis})"
            print(f"[{idx:02d}/{len(bundles):02d}] {bdir.name:35s} ops={len(all_ids):4d} -> {status}")

    print("\n=== SUMMARY ===")
    print(f"Bundles checked : {len(bundles)}")
    print(f"Total read ops  : {total_ops}")
    print(f"UNKNOWN skipped : {total_unknown}")
    print(f"Mismatches      : {len(mismatches)}")
    if mismatches:
        print("\n=== MISMATCH DETAILS ===")
        for m in mismatches[:50]:
            print(" -", m)
        return 1
    print("RESULT: 100% MATCH (0 mismatches) -> Ready for Gate G2 sign-off!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
