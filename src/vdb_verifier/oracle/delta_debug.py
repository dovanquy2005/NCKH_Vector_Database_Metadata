"""Delta Debugging (ddmin) trace minimizer for failure-inducing execution histories.

Aligned with Zeller & Hildebrandt (2002) [11], RQ5, Section 7.3 (field #8), and Section 9.3.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from vdb_verifier.core.models import TraceEntry


def ddmin_trace(
    trace: list[TraceEntry],
    reproduces: Callable[[list[TraceEntry]], bool],
) -> list[TraceEntry]:
    """Minimize a failure-inducing trace using Zeller's ddmin algorithm.

    Returns the smallest 1-minimal sub-trace for which reproduces(subtrace) is True.
    """
    if not trace or not reproduces(trace):
        return list(trace)

    current = list(trace)
    n = 2

    while len(current) >= 2:
        chunk_size = max(1, len(current) // n)
        chunks: list[list[TraceEntry]] = []
        idx = 0
        while idx < len(current):
            end = min(len(current), idx + chunk_size)
            chunks.append(current[idx:end])
            idx = end

        reduced = False

        # 1. Try single chunks (aggressive reduction)
        for chunk in chunks:
            if len(chunk) < len(current) and reproduces(chunk):
                current = chunk
                n = 2
                reduced = True
                break
        if reduced:
            continue

        # 2. Try complements (remove one chunk at a time)
        for i in range(len(chunks)):
            complement = [e for j, c in enumerate(chunks) if j != i for e in c]
            if complement and len(complement) < len(current) and reproduces(complement):
                current = complement
                n = max(n - 1, 2)
                reduced = True
                break
        if reduced:
            continue

        # 3. Increase granularity
        if n >= len(current):
            break
        n = min(len(current), n * 2)

    return current


def save_minimized_trace(trace: list[TraceEntry], output_path: str | Path) -> Path:
    """Persist minimized 16-field trace to minimized_traces/<verdict_id>.jsonl."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for entry in trace:
            f.write(entry.to_jsonl_line())
            f.write("\n")
    return path
