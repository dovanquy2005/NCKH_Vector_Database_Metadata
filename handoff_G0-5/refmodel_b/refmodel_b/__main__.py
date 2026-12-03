"""CLI entry point for Reference Model B (refmodel_b).

Usage:
    python -m refmodel_b --bundle DIR --out OUT.jsonl [--budget N] [--op-ids 1,2,3]
"""
from __future__ import annotations

import argparse
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reference Model B (refmodel_b)")
    parser.add_argument("--bundle", required=True, type=Path, help="Input bundle directory")
    parser.add_argument("--out", required=True, type=Path, help="Output JSONL file path")
    parser.add_argument("--budget", type=int, default=1_000_000, help="Step budget per read op")
    parser.add_argument("--op-ids", type=str, default=None, help="Comma-separated op_ids to evaluate")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    op_ids = (
        {int(x.strip()) for x in args.op_ids.split(",") if x.strip()}
        if args.op_ids
        else None
    )
    raise NotImplementedError(
        f"TODO (Ban 2): Implement refmodel_b for bundle={args.bundle}, out={args.out}, "
        f"budget={args.budget}, op_ids={op_ids}"
    )


if __name__ == "__main__":
    main()
