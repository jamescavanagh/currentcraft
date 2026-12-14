"""A bound on work that waits for a person. Pure Python: no I/O and no slice imports.

Design source: docs/architecture/SAFEGUARD_ADOPTION.md. Accepting a request for review creates an obligation that
only a person can discharge, so the intake has to know how much is already waiting before it accepts more.
A refusal is explicit and nothing is queued, dropped or decided by it.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Optional, Protocol, runtime_checkable

from .safeguards import admit

WaitingReason = Literal["ok", "full", "stalled", "stale_reading"]


@dataclass(frozen=True)
class WaitingReading:
    """How much is waiting in one queue, as observed at one time. ``oldest_since`` is None only when nothing waits."""

    queue: str
    waiting: int
    oldest_since: Optional[datetime]
    observed_at: datetime

    def __post_init__(self):
        if not self.queue or type(self.waiting) is not int or self.waiting < 0:
            raise ValueError("a reading needs a queue name and a non-negative count")
        for name in ("oldest_since", "observed_at"):
            value = getattr(self, name)
            if value is not None and value.tzinfo is None:
                raise ValueError(f"{name} must be timezone-aware")
        if (self.waiting == 0) != (self.oldest_since is None):
            raise ValueError("oldest_since is given exactly when something waits")
        if self.oldest_since is not None and self.oldest_since > self.observed_at:
            raise ValueError("the oldest item cannot be newer than the observation")


@dataclass(frozen=True)
class WaitingBound:
    """The most that may wait, and optionally the longest the oldest item may have waited before intake stops."""

    max_waiting: int
    max_age: Optional[timedelta] = None
    max_reading_age: timedelta = timedelta(minutes=5)

    def __post_init__(self):
        if type(self.max_waiting) is not int or self.max_waiting < 1:
            raise ValueError("max_waiting must be a positive integer")
        if self.max_age is not None and self.max_age <= timedelta(0):
            raise ValueError("max_age must be positive")
        if self.max_reading_age <= timedelta(0):
            raise ValueError("max_reading_age must be positive")


@dataclass(frozen=True)
class WaitingDecision:
    """Whether one more item may be accepted, and why not. Never an approval of the item itself."""

    admitted: bool
    reason: WaitingReason
    reading: WaitingReading
    bound: WaitingBound


class WaitingWorkRefused(Exception):
    """The queue is at its bound, is not draining, or could not be read currently. Nothing was accepted."""

    def __init__(self, decision: WaitingDecision):
        super().__init__(f"{decision.reading.queue}: {decision.reason} "
                         f"({decision.reading.waiting} waiting, bound {decision.bound.max_waiting})")
        self.decision = decision


@runtime_checkable
class WaitingWorkPort(Protocol):
    """Reads how much waits in a queue. An adapter answers from the authority for that queue, not from a cache."""

    def reading(self, queue: str) -> WaitingReading: ...


def admit_waiting(reading: WaitingReading, bound: WaitingBound, at: datetime) -> WaitingDecision:
    """Decide whether one more item may wait. Fails closed: a reading that is old or from the future admits nothing."""
    if at.tzinfo is None:
        raise ValueError("at must be timezone-aware")
    age = at - reading.observed_at
    if age < timedelta(0) or age > bound.max_reading_age:
        return WaitingDecision(False, "stale_reading", reading, bound)
    if not admit(reading.waiting, bound.max_waiting).admitted:
        return WaitingDecision(False, "full", reading, bound)
    if bound.max_age is not None and reading.oldest_since is not None and at - reading.oldest_since > bound.max_age:
        return WaitingDecision(False, "stalled", reading, bound)
    return WaitingDecision(True, "ok", reading, bound)
