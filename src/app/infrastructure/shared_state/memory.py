"""In-memory shared-state adapters for tests, examples and offline runs. Single process; nothing is durable."""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Optional
from uuid import UUID

from app.application.shared_state.contracts import BackupReceipt, Proposal, Receipt, SharedStateDocument
from app.application.shared_state.safeguards import Admission, BoundedInbox, Snapshot
from app.application.shared_state.services import check_copy, check_successor, encode_document


def _decode(snapshot: Snapshot) -> SharedStateDocument:
    return SharedStateDocument.model_validate(snapshot.value())


class MemoryStateStore:
    """Holds the document as an immutable snapshot and decodes a fresh copy on every load."""

    def __init__(self):
        self._snapshot: Optional[Snapshot] = None
        self._lock = threading.Lock()

    def load(self) -> Optional[SharedStateDocument]:
        snapshot = self._snapshot
        return None if snapshot is None else _decode(snapshot)

    def commit(self, document: SharedStateDocument, *, expected_version: int) -> None:
        snapshot = encode_document(document)
        with self._lock:
            check_successor(self.load(), document, expected_version)
            self._snapshot = snapshot


class MemoryStateBackup:
    """Keeps every backed-up version in order. Stands in for the persistence layer in tests and examples."""

    def __init__(self):
        self._history: dict = {}

    def head(self, state_id: UUID) -> Optional[BackupReceipt]:
        history = self._history.get(state_id)
        return self._receipt(_decode(history[-1]), len(history), stored=False) if history else None

    def latest(self, state_id: UUID) -> Optional[SharedStateDocument]:
        history = self._history.get(state_id)
        return _decode(history[-1]) if history else None

    def put(self, document: SharedStateDocument, at: datetime) -> BackupReceipt:
        snapshot = encode_document(document)
        history = self._history.setdefault(document.state_id, [])
        held = _decode(history[-1]) if history else None
        if not check_copy(held, document):
            return self._receipt(held, len(history), stored=False)
        history.append(snapshot)
        return self._receipt(document, len(history), stored=True)

    @staticmethod
    def _receipt(document: SharedStateDocument, sequence: int, *, stored: bool) -> BackupReceipt:
        return BackupReceipt(state_id=document.state_id, version=document.version, digest=document.digest(),
                             sequence=sequence, stored=stored)


class MemoryChannel:
    """A participant's side of an exchange held in memory: a bounded inbox of unsent proposals and what came back."""

    def __init__(self, participant: str, *, capacity: int = 64):
        self.participant = participant
        self._inbox: BoundedInbox = BoundedInbox(capacity, key=lambda proposal: proposal.operation_id)
        self.document: Optional[SharedStateDocument] = None
        self.receipts: list = []

    def __len__(self) -> int:
        return len(self._inbox)

    def offer(self, proposal: Proposal) -> Admission:
        return self._inbox.offer(proposal)

    def pull(self, limit: int) -> tuple[Proposal, ...]:
        return self._inbox.take(limit)

    def push(self, document: Optional[SharedStateDocument], receipts: tuple[Receipt, ...]) -> None:
        self.document = document
        self.receipts.extend(receipts)
