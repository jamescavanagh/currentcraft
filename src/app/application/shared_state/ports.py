"""Ports of the shared-state slice. Array-free Protocols; adapters live in app.infrastructure.shared_state."""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Protocol, runtime_checkable
from uuid import UUID

from .contracts import BackupReceipt, Proposal, Receipt, SharedStateDocument


class StaleDocument(Exception):
    """The store does not hold the version the write was based on. Reload and decide again; never overwrite."""


class CorruptState(Exception):
    """Stored state could not be read back as a valid document. The message never contains stored content."""


class StateDiverged(Exception):
    """A copy is ahead of its authority or differs from it. Stop and reconcile; nobody picks a winner silently."""


class DocumentTooLarge(ValueError):
    """The store cannot hold this document within its own byte budget. Nothing was written."""


@runtime_checkable
class StateStore(Protocol):
    """The authority for the document. ``commit`` replaces the whole document in one step or not at all, and only
    when the store still holds ``expected_version`` (0 means the store is empty). It raises ``StaleDocument`` when
    the store moved on and ``DocumentTooLarge`` when the document does not fit the store."""

    def load(self) -> Optional[SharedStateDocument]: ...
    def commit(self, document: SharedStateDocument, *, expected_version: int) -> None: ...


@runtime_checkable
class StateBackup(Protocol):
    """A copy of committed versions in the persistence layer. Used for recovery; participants never write to it."""

    def head(self, state_id: UUID) -> Optional[BackupReceipt]: ...
    def put(self, document: SharedStateDocument, at: datetime) -> BackupReceipt: ...
    def latest(self, state_id: UUID) -> Optional[SharedStateDocument]: ...


@runtime_checkable
class ParticipantChannel(Protocol):
    """How one participant's proposals arrive and how the document and receipts go back. Transport, credentials and
    the mapping to a real working surface are the adapter's business and stay out of the application layer."""

    participant: str

    def pull(self, limit: int) -> tuple[Proposal, ...]: ...
    def push(self, document: Optional[SharedStateDocument], receipts: tuple[Receipt, ...]) -> None: ...
