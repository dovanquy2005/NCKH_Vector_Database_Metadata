"""Điểm vào khi chạy python -m refmodel_b từ terminal."""
from __future__ import annotations

import argparse
from pathlib import Path

from .evaluate import evaluate_bundle
from .io_utils import load_bundle, write_output


def parse_args() -> argparse.Namespace:
    """Đọc đường dẫn bundle, tệp đầu ra, ngân sách và ID cần xuất."""
    parser = argparse.ArgumentParser(description="Reference Model B (refmodel_b)")
    parser.add_argument(
        "--bundle", required=True, type=Path, help="Input bundle directory"
    )
    parser.add_argument(
        "--out", required=True, type=Path, help="Output JSONL file path"
    )
    parser.add_argument(
        "--budget", type=int, default=1_000_000, help="Step budget per read op"
    )
    parser.add_argument(
        "--op-ids",
        type=str,
        default=None,
        help="Comma-separated op_ids to evaluate",
    )
    return parser.parse_args()


def main() -> None:
    """Đọc bundle, chạy bộ đánh giá rồi ghi từng kết quả ra JSONL."""
    args = parse_args()
    # Đổi chuỗi như 3,5 thành tập ID để chọn kết quả cần xuất.
    op_ids = (
        {int(x.strip()) for x in args.op_ids.split(",") if x.strip()}
        if args.op_ids
        else None
    )
    bundle = load_bundle(args.bundle)
    records = evaluate_bundle(bundle, budget=args.budget, op_ids=op_ids)

    write_output(args.out, records)


if __name__ == "__main__":
    main()
