"""CLI entry point for Reference Model A (refmodel_a)."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .evaluate import evaluate_bundle
from .io_utils import BundleValidationError, load_bundle, write_output


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reference Model A (refmodel_a)")
    parser.add_argument("--bundle", required=True, type=Path, help="Input bundle directory")
    parser.add_argument("--out", required=True, type=Path, help="Output JSONL file path")
    parser.add_argument("--budget", type=int, default=1_000_000, help="Step budget per read op")
    parser.add_argument("--op-ids", type=str, default=None, help="Comma-separated op_ids")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.budget <= 0:
        print(f"Error: --budget must be positive, got {args.budget}", file=sys.stderr)
        return 2
    try:
        op_ids = (
            {int(x.strip()) for x in args.op_ids.split(",") if x.strip()}
            if args.op_ids is not None
            else None
        )
        bundle = load_bundle(args.bundle)
        records = evaluate_bundle(bundle, budget=args.budget, op_ids=op_ids)
        write_output(records, args.out)
    except (BundleValidationError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
