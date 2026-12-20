"""Execution limits and clocks.

The profile requires finite limits on composition depth, agent invocations,
remote calls, concurrency and elapsed time, and requires a request that exceeds
a limit to fail closed rather than continue. The notary enforces the same limits
it reports in every receipt, through two small objects:

* ``Limits`` - the numbers, published in the receipt.
* ``Budget`` - the counters, with an injected clock so an offline replay is
  byte-for-byte reproducible.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol

__all__ = ["Limits", "Budget", "BudgetExceeded", "Clock", "VirtualClock", "RealClock"]


class Clock(Protocol):
    def now_ms(self) -> int: ...


class RealClock:
    def now_ms(self) -> int:
        return int(time.time() * 1000)


class VirtualClock:
    """A clock that only moves when a recorded exchange tells it to."""

    def __init__(self, start_ms: int = 0) -> None:
        self._ms = int(start_ms)

    def now_ms(self) -> int:
        return self._ms

    def advance(self, ms: int) -> None:
        if ms < 0:
            raise ValueError("time does not move backwards")
        self._ms += int(ms)


class BudgetExceeded(Exception):
    def __init__(self, kind: str, limit: float) -> None:
        self.kind = kind
        self.limit = limit
        super().__init__(f"{kind} limit of {limit} exceeded")


@dataclass(frozen=True)
class Limits:
    """The published limits of one notary run (spec 3.1, "bound execution")."""

    depth: int = 3
    agent_calls: int = 12
    remote_calls: int = 6
    concurrency: int = 2
    seconds: int = 60
    load_ms: int = 20_000
    per_probe_seconds: dict[str, int] = field(
        default_factory=lambda: {
            "P1": 5, "P2": 5, "P3": 3, "P4": 20, "P5": 10, "P6": 8, "P7": 9,
        }
    )

    def as_dict(self) -> dict:
        return {
            "depth": self.depth,
            "agent_calls": self.agent_calls,
            "remote_calls": self.remote_calls,
            "concurrency": self.concurrency,
            "seconds": self.seconds,
            "load_ms": self.load_ms,
            "per_probe_seconds": dict(self.per_probe_seconds),
        }


class Budget:
    """Counters for one notary run."""

    def __init__(self, limits: Limits, clock: Clock, started_ms: int | None = None) -> None:
        self.limits = limits
        self.clock = clock
        self.started_ms = clock.now_ms() if started_ms is None else started_ms
        self.remote_calls = 0
        self.agent_calls = 0
        self.depth = 0
        self.max_depth_seen = 0
        self.probe_deadline: dict[str, int] = {}

    # -- counters ---------------------------------------------------------
    def charge_remote(self, count: int = 1) -> None:
        self.remote_calls += count
        if self.remote_calls > self.limits.remote_calls:
            raise BudgetExceeded("remote_calls", self.limits.remote_calls)
        self._charge_time()

    def charge_agent(self, count: int = 1) -> None:
        self.agent_calls += count
        if self.agent_calls > self.limits.agent_calls:
            raise BudgetExceeded("agent_calls", self.limits.agent_calls)
        self._charge_time()

    def enter(self, depth: int) -> None:
        self.depth = depth
        self.max_depth_seen = max(self.max_depth_seen, depth)
        if depth > self.limits.depth:
            raise BudgetExceeded("depth", self.limits.depth)
        self._charge_time()

    def _charge_time(self) -> None:
        if self.elapsed_seconds() > self.limits.seconds:
            raise BudgetExceeded("seconds", self.limits.seconds)

    # -- reporting --------------------------------------------------------
    def elapsed_ms(self) -> int:
        return self.clock.now_ms() - self.started_ms

    def elapsed_seconds(self) -> int:
        return self.elapsed_ms() // 1000

    def snapshot(self) -> dict:
        return {
            "remote_calls": self.remote_calls,
            "agent_calls": self.agent_calls,
            "max_depth": self.max_depth_seen,
            "elapsed_ms": self.elapsed_ms(),
            "limits": self.limits.as_dict(),
        }
