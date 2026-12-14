"""Back the shared state up into the persistence layer as a versioned aggregate, through the existing ports only.

Each backed-up version is one aggregate version: full history, compare-and-swap, one transaction per ``put``. No
transaction spans the state store and the database; ``SharedStateService`` bounds how far this copy may lag.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from app.application.persistence.contracts import VersionedRecord
from app.application.persistence.ports import UnitOfWorkFactory
from app.application.shared_state.contracts import BackupReceipt, SharedStateDocument
from app.application.shared_state.ports import CorruptState
from app.application.shared_state.services import check_copy, encode_document

AGGREGATE_TYPE = "shared_state"
PAYLOAD_SCHEMA = "shared-state-v1"


def _document(record: VersionedRecord) -> SharedStateDocument:
    try:
        return SharedStateDocument.model_validate(record.payload)
    except ValueError:
        raise CorruptState("backup record is not a valid shared-state document") from None


def _receipt(record: VersionedRecord, *, stored: bool) -> BackupReceipt:
    document = _document(record)
    return BackupReceipt(state_id=document.state_id, version=document.version, digest=document.digest(),
                         sequence=record.version, stored=stored)


class AggregateStateBackup:
    """``StateBackup`` on ``UnitOfWork.aggregates``. A concurrent backup surfaces as the repository's version
    conflict: reload and repeat."""

    def __init__(self, uow_factory: UnitOfWorkFactory):
        self._uow_factory = uow_factory

    def head(self, state_id: UUID) -> Optional[BackupReceipt]:
        with self._uow_factory() as uow:
            record = uow.aggregates.get(AGGREGATE_TYPE, state_id)
        return None if record is None else _receipt(record, stored=False)

    def latest(self, state_id: UUID) -> Optional[SharedStateDocument]:
        with self._uow_factory() as uow:
            record = uow.aggregates.get(AGGREGATE_TYPE, state_id)
        return None if record is None else _document(record)

    def put(self, document: SharedStateDocument, at: datetime) -> BackupReceipt:
        payload = encode_document(document).value()
        with self._uow_factory() as uow:
            record = uow.aggregates.get(AGGREGATE_TYPE, document.state_id)
            if not check_copy(None if record is None else _document(record), document):
                return _receipt(record, stored=False)
            sequence = record.version if record is not None else None
            saved = uow.aggregates.save(
                VersionedRecord(aggregate_type=AGGREGATE_TYPE, aggregate_id=document.state_id,
                                version=(sequence or 0) + 1, schema_version=PAYLOAD_SCHEMA, payload=payload,
                                recorded_at=at), sequence)
            uow.commit()
        return _receipt(saved, stored=True)
