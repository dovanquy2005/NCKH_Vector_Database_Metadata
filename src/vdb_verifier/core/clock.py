"""Monotonic clock utilities (CLOCK_MONOTONIC) for 16-field execution traces."""

from __future__ import annotations

import time
from dataclasses import dataclass


def now_monotonic_ns() -> int:
    """Return current monotonic timestamp in nanoseconds (immune to NTP wall-clock jumps)."""
    return time.monotonic_ns()


@dataclass(frozen=True, slots=True)
class TimeInterval:
    """Invocation and response monotonic timestamps for an operation."""

    invoke_ts: int
    response_ts: int

    def __post_init__(self) -> None:
        if self.invoke_ts < 0 or self.response_ts < 0:
            raise ValueError("Monotonic timestamps must be non-negative.")
        if self.response_ts < self.invoke_ts:
            raise ValueError(
                f"Response_TS ({self.response_ts}) cannot be earlier than Invoke_TS ({self.invoke_ts})."
            )

    @property
    def duration_ns(self) -> int:
        return self.response_ts - self.invoke_ts

    def happens_before(self, other: TimeInterval) -> bool:
        """Real-time precedence: op1 <_rt op2 iff Response_TS(op1) < Invoke_TS(op2)."""
        return self.response_ts < other.invoke_ts

    def is_concurrent_with(self, other: TimeInterval) -> bool:
        """Two operations overlap in real time iff neither happens before the other."""
        return not self.happens_before(other) and not other.happens_before(self)


def happens_before(response_ts_a: int, invoke_ts_b: int) -> bool:
    """Check op_a <_rt op_b using monotonic timestamps."""
    return response_ts_a < invoke_ts_b
