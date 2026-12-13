"""Eight safeguards, one for each failure the shared state has to survive. Pure Python: no I/O and no slice imports.

Design source: docs/architecture/SHARED_STATE.md. Each class or function names one protection once, so domain code
does not have to rebuild it: the domain supplies rules (predicates, owners, bounds) and the kernel applies them.
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Generic, Iterable, Literal, Mapping, Optional, Sequence, TypeVar

S = TypeVar("S")
T = TypeVar("T")
R = TypeVar("R")

SAFEGUARDS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("invariants", "valid state", ("Invariant", "InvariantSet")),
    ("idempotency", "one intended effect", ("IdempotencyLedger", "LedgerDecision")),
    ("atomicity", "coherent transition", ("transition", "TransitionRefused")),
    ("optimistic concurrency", "decisions based on current state", ("stale_names",)),
    ("backpressure", "bounded obligations", ("admit", "Admission", "BoundedInbox")),
    ("state ownership", "authoritative truth", ("OwnershipMap", "compare_copy")),
    ("immutability", "stable observation", ("Snapshot", "canonical_bytes", "canonical_digest")),
    ("structured concurrency", "bounded lifetime of work", ("WorkScope", "ScopeReport", "ScopeClosed")),
)
"""Concept, what it protects, and the names in this module that implement it."""


# --- immutability: stable observation -----------------------------------------------------------------------------

def canonical_bytes(value) -> bytes:
    """Canonical UTF-8 JSON: sorted keys, no insignificant whitespace; NaN and infinities are refused."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def canonical_digest(value) -> str:
    """SHA-256 of the canonical JSON form. Key order and whitespace never change it."""
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    """Immutable bytes plus their digest.

    ``value()`` decodes a fresh object on every call, so two holders never share a mutable structure and nothing one
    holder does can change what another observes. A frozen model is only frozen at the top; bytes are frozen through.
    """

    payload: bytes
    digest: str

    def __post_init__(self):
        if type(self.payload) is not bytes:
            raise TypeError("a snapshot holds immutable bytes")

    @classmethod
    def of(cls, value) -> "Snapshot":
        data = canonical_bytes(value)
        return cls(data, hashlib.sha256(data).hexdigest())

    def value(self):
        if hashlib.sha256(self.payload).hexdigest() != self.digest:
            raise ValueError("snapshot bytes do not match their digest")
        return json.loads(self.payload)


# --- invariants: valid state --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Invariant(Generic[S]):
    """A named condition that must hold in every committed state. The domain writes ``holds``; the kernel applies it."""

    invariant_id: str
    description: str
    holds: Callable[[S], bool]


class InvariantSet(Generic[S]):
    """Invariants checked together against a candidate state before it is committed."""

    def __init__(self, invariants: Iterable[Invariant[S]] = ()):
        self._invariants = tuple(invariants)
        ids = [i.invariant_id for i in self._invariants]
        if len(set(ids)) != len(ids):
            raise ValueError("invariant ids must be unique")

    def ids(self) -> tuple[str, ...]:
        return tuple(i.invariant_id for i in self._invariants)

    def violations(self, state: S) -> tuple[str, ...]:
        """Ids of the invariants ``state`` breaks, in declaration order.

        A predicate that raises counts as broken: a rule that cannot be evaluated is not satisfied.
        """
        broken = []
        for invariant in self._invariants:
            try:
                ok = bool(invariant.holds(state))
            except Exception:  # noqa: BLE001 - fail closed on any rule that cannot be evaluated
                ok = False
            if not ok:
                broken.append(invariant.invariant_id)
        return tuple(broken)


# --- idempotency: one intended effect -----------------------------------------------------------------------------

@dataclass(frozen=True)
class LedgerDecision(Generic[R]):
    """``new``: never seen. ``replay``: same key and fingerprint, ``result`` is the first outcome.
    ``key_reuse``: same key with a different fingerprint; the caller must refuse."""

    kind: Literal["new", "replay", "key_reuse"]
    result: Optional[R] = None


class IdempotencyLedger(Generic[R]):
    """A bounded record of applied intents. Immutable: ``record`` returns a new ledger.

    The key identifies the intent; the fingerprint binds the key to its content, so a key cannot be reused for a
    different request. The window bounds the record. What keeps a retry older than the window from applying twice is
    the caller's revision check, not this ledger.
    """

    def __init__(self, entries: Iterable[tuple[str, str, R]] = (), *, window: int):
        if type(window) is not int or window < 1:
            raise ValueError("window must be a positive integer")
        self._window = window
        self._entries = tuple(entries)[-window:]
        self._index = {key: (fingerprint, result) for key, fingerprint, result in self._entries}
        if len(self._index) != len(self._entries):
            raise ValueError("ledger keys must be unique")

    @property
    def entries(self) -> tuple[tuple[str, str, R], ...]:
        return self._entries

    def decide(self, key: str, fingerprint: str) -> LedgerDecision[R]:
        seen = self._index.get(key)
        if seen is None:
            return LedgerDecision("new")
        return LedgerDecision("replay", seen[1]) if seen[0] == fingerprint else LedgerDecision("key_reuse")

    def record(self, key: str, fingerprint: str, result: R) -> "IdempotencyLedger[R]":
        if key in self._index:
            raise ValueError("key already recorded")
        return IdempotencyLedger(self._entries + ((key, fingerprint, result),), window=self._window)


# --- optimistic concurrency: decisions based on current state -----------------------------------------------------

def stale_names(current: Mapping[str, int], expected: Mapping[str, int]) -> tuple[str, ...]:
    """Names whose expected revision is not the current one; a missing name has revision 0.

    An empty result means every decision was based on the state as it is now. Anything else is refused, never merged
    and never overwritten.
    """
    return tuple(sorted(name for name, revision in expected.items() if current.get(name, 0) != revision))


# --- atomicity: coherent transition -------------------------------------------------------------------------------

class TransitionRefused(Exception):
    """A candidate state broke invariants. Nothing was changed. ``violations`` holds the invariant ids."""

    def __init__(self, violations: tuple[str, ...]):
        super().__init__("transition refused: " + ", ".join(violations))
        self.violations = violations


def transition(current: S, steps: Sequence[Callable[[S], S]], invariants: InvariantSet[S]) -> S:
    """Run every step on a private candidate and return it only if all steps ran and every invariant holds.

    Steps return new values and ``current`` is never modified, so a failure in any step leaves the caller exactly
    where it started. This is atomicity for one value in memory. Making the result durable in one write is the
    store's job, and whatever a second system must also do lies outside this boundary and needs its own recovery.
    """
    candidate = current
    for step in steps:
        candidate = step(candidate)
    broken = invariants.violations(candidate)
    if broken:
        raise TransitionRefused(broken)
    return candidate


# --- backpressure: bounded obligations ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Admission:
    """Whether one more obligation fits under the bound. A refusal is explicit: nothing is queued or dropped."""

    admitted: bool
    depth: int
    capacity: int


def admit(depth: int, capacity: int) -> Admission:
    """Admit one more unit of work only while ``depth`` is below ``capacity``."""
    if type(capacity) is not int or capacity < 1 or type(depth) is not int or depth < 0:
        raise ValueError("capacity must be a positive integer and depth a non-negative integer")
    return Admission(depth < capacity, depth, capacity)


class BoundedInbox(Generic[T]):
    """First-in first-out buffer with a hard capacity.

    ``offer`` refuses when full instead of blocking or dropping, and an item whose key is already waiting does not take
    a second slot, so a producer that retries cannot fill the inbox with copies of one intent.
    """

    def __init__(self, capacity: int, key: Callable[[T], str]):
        admit(0, capacity)
        self._capacity = capacity
        self._key = key
        self._items: deque = deque()
        self._keys: set = set()

    def __len__(self) -> int:
        return len(self._items)

    def offer(self, item: T) -> Admission:
        key = self._key(item)
        if key in self._keys:
            return Admission(True, len(self._items), self._capacity)
        decision = admit(len(self._items), self._capacity)
        if not decision.admitted:
            return decision
        self._items.append(item)
        self._keys.add(key)
        return Admission(True, len(self._items), self._capacity)

    def take(self, limit: int) -> tuple[T, ...]:
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        taken = []
        while self._items and len(taken) < limit:
            item = self._items.popleft()
            self._keys.discard(self._key(item))
            taken.append(item)
        return tuple(taken)


# --- state ownership: authoritative truth -------------------------------------------------------------------------

class OwnershipMap:
    """Exactly one owner per name. Many may hold a copy; one may write.

    The map says which participant is allowed to write which section. It does not authenticate anyone: proving that
    a caller is the participant it names belongs to the composition root, and no entry here is an authority to
    release work.
    """

    def __init__(self, owners: Mapping[str, str]):
        self._owners = dict(owners)
        if any(not isinstance(k, str) or not isinstance(v, str) or not k or not v for k, v in self._owners.items()):
            raise ValueError("ownership needs non-empty section and owner names")

    def owner_of(self, name: str) -> Optional[str]:
        return self._owners.get(name)

    def may_write(self, participant: str, name: str) -> bool:
        return self._owners.get(name) == participant

    def owned_by(self, participant: str) -> tuple[str, ...]:
        return tuple(sorted(name for name, owner in self._owners.items() if owner == participant))


def compare_copy(authority_version: int, copy_version: int,
                 consistent: bool) -> Literal["empty", "in_sync", "copy_behind", "authority_missing", "diverged"]:
    """Classify a copy against its authority. Version 0 means "holds nothing".

    ``consistent`` is False when the two were compared and do not match. Copies follow; they never lead: a copy that
    is ahead of its authority, or that differs where it can be compared, has diverged, and nobody picks a winner
    silently.
    """
    if authority_version == 0:
        return "empty" if copy_version == 0 else "authority_missing"
    if copy_version > authority_version or not consistent:
        return "diverged"
    return "in_sync" if copy_version == authority_version else "copy_behind"


# --- structured concurrency: bounded lifetime of work -------------------------------------------------------------

class ScopeClosed(Exception):
    """Work was attempted after its scope ended."""


@dataclass(frozen=True)
class ScopeReport:
    """What a scope left behind when it closed."""

    name: str
    outcome: str
    reason: Optional[str]
    abandoned: tuple[str, ...]
    handoffs: tuple[str, ...]


class WorkScope:
    """A lifetime for work. A child never outlives its parent, and work may outlive a scope only through a recorded
    hand-off.

    Cooperative: a scope cannot interrupt a running call. Work asks ``is_open`` at the points where it would have an
    effect, and the shared-state service asks before every write. ``outcome`` in the report is ``completed`` or
    ``cancelled``; ``abandoned`` lists children that were still open and were cancelled with their parent.
    """

    def __init__(self, name: str, *, deadline: Optional[datetime] = None, parent: Optional["WorkScope"] = None):
        if deadline is not None and deadline.tzinfo is None:
            raise ValueError("deadline must be timezone-aware")
        self.name = name
        self._deadline = deadline
        self._parent = parent
        self._children: list = []
        self._handoffs: list = []
        self._state = "open"
        self._reason: Optional[str] = None

    def child(self, name: str, *, deadline: Optional[datetime] = None) -> "WorkScope":
        if self._state != "open":
            raise ScopeClosed(f"{self.name}: cannot start work in a closed scope")
        scope = WorkScope(name, deadline=deadline, parent=self)
        self._children.append(scope)
        return scope

    def is_open(self, at: datetime) -> bool:
        if self._state != "open" or (self._deadline is not None and at >= self._deadline):
            return False
        return self._parent is None or self._parent.is_open(at)

    def require_open(self, at: datetime) -> None:
        if not self.is_open(at):
            raise ScopeClosed(f"{self.name}: scope is closed")

    def hand_off(self, reference: str) -> None:
        """Record work that is meant to outlive this scope, for example a backup still to be made."""
        if self._state != "open":
            raise ScopeClosed(f"{self.name}: cannot hand off from a closed scope")
        self._handoffs.append(reference)

    def cancel(self, reason: str) -> None:
        if self._state == "open":
            self._state, self._reason = "cancelled", reason
            for scope in self._children:
                scope.cancel("parent cancelled")

    def close(self) -> ScopeReport:
        abandoned = tuple(scope.name for scope in self._children if scope._state == "open")
        for scope in self._children:
            scope.cancel("parent closed")
        if self._state == "open":
            self._state = "completed"
        return ScopeReport(self.name, self._state, self._reason, abandoned, tuple(self._handoffs))

    def __enter__(self) -> "WorkScope":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            self.cancel("failed")
        self.close()
