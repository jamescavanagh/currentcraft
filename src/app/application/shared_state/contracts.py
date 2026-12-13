"""Shared-state contracts: one versioned JSON document that several participants read and propose changes to.

Design source: docs/architecture/SHARED_STATE.md. Pydantic only; no files, drivers or connections. A participant is an
opaque handle for a working surface (for example a work-tracker artifact or a service). It is never a person, and
holding a handle is neither identity nor authority.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal, Optional
from uuid import UUID

from pydantic import Field, JsonValue, NonNegativeInt, PositiveInt, StringConstraints, model_validator

from app.application.common.contracts import _Frozen

from .safeguards import canonical_digest

SCHEMA_VERSION = "currentcraft-shared-state/v1"
Handle = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.-]{0,79}$")]
OperationId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:-]{8,80}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
MAX_SECTIONS = 256
MAX_WRITES = 16

ReceiptStatus = Literal["applied", "replayed", "stale", "not_owner", "invariant_violation", "key_reuse", "overloaded",
                        "scope_closed"]
RECEIPT_STATUS_MEANINGS = {
    "applied": "A new document version was written. The only status that changes state.",
    "replayed": "This intent was already applied. The first outcome is returned and nothing changes.",
    "stale": "An expected revision is behind the current one. Reload and decide again.",
    "not_owner": "The participant does not own a section it tried to write.",
    "invariant_violation": "The resulting document would break a declared invariant.",
    "key_reuse": "The operation id was already used for different content.",
    "overloaded": "Obligations are at their bound. Retry the same proposal later.",
    "scope_closed": "The lifetime of the work ended before the write.",
}
"""Meaning of every receipt status, in the order a proposal can meet them."""


class Section(_Frozen):
    """One named part of the document. Exactly one participant owns it; everyone else holds a copy."""

    name: Handle = Field(description="Section handle, unique within the document.")
    owner: Handle = Field(description="Participant that wrote this revision under the ownership map. Not a person.")
    revision: PositiveInt = Field(description="Per-section revision, 1 on first write. Proposals are compared with it.")
    payload: dict[str, JsonValue] = Field(description="Section content as a JSON object. Opaque to the kernel.")
    payload_digest: Digest = Field(description="SHA-256 of the canonical payload. A mismatch means the payload "
                                               "changed after it was written.")

    @model_validator(mode="after")
    def _rules(self):
        if canonical_digest(self.payload) != self.payload_digest:
            raise ValueError("payload does not match payload_digest")
        return self


class LedgerEntry(_Frozen):
    """One applied proposal, kept so that a retry of the same intent is answered instead of applied again."""

    operation_id: OperationId = Field(description="Idempotency key the participant minted for one intent.")
    intent_digest: Digest = Field(description="Digest of the proposal content. The same key with other content is "
                                              "refused.")
    participant: Handle = Field(description="Participant that submitted the proposal.")
    version: PositiveInt = Field(description="Document version the proposal produced.")


class SharedStateDocument(_Frozen):
    """One committed version of the shared state: its sections, their revisions and the idempotency ledger."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    state_id: UUID = Field(description="Opaque identity of the shared state; never a business number.")
    version: PositiveInt = Field(description="Monotonic document version, 1 on creation. The store compares and "
                                             "swaps on it.")
    parent_digest: Optional[Digest] = Field(default=None, description="Digest of the previous version; null only "
                                                                      "for version 1.")
    committed_at: datetime = Field(description="When this version was committed (timezone-aware).")
    sections: tuple[Section, ...] = Field(default=(), max_length=MAX_SECTIONS,
                                          description="Sections sorted by name; names are unique.")
    ledger: tuple[LedgerEntry, ...] = Field(default=(), description="Applied proposals, oldest first, bounded by "
                                                                    "the ledger window.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        if self.committed_at.tzinfo is None:
            raise ValueError("committed_at must be timezone-aware")
        names = [s.name for s in self.sections]
        if names != sorted(set(names)):
            raise ValueError("sections must be sorted by name and unique")
        if (self.version == 1) != (self.parent_digest is None):
            raise ValueError("parent_digest is null exactly for version 1")
        versions = [e.version for e in self.ledger]
        if len({e.operation_id for e in self.ledger}) != len(versions):
            raise ValueError("ledger operation ids must be unique")
        if versions != sorted(set(versions)) or (versions and versions[-1] > self.version):
            raise ValueError("ledger versions must increase and stay within the document version")
        return self

    def section(self, name: str) -> Optional[Section]:
        return next((s for s in self.sections if s.name == name), None)

    def revisions(self) -> dict[str, int]:
        return {s.name: s.revision for s in self.sections}

    def digest(self) -> str:
        """SHA-256 of the canonical document. The commit time is normalised to UTC so the digest names an instant,
        not a spelling of it."""
        body = self.model_dump(mode="json", exclude={"committed_at"})
        body["committed_at"] = self.committed_at.astimezone(timezone.utc).isoformat(timespec="microseconds")
        return canonical_digest(body)


class SectionWrite(_Frozen):
    """One section a proposal replaces, pinned to the revision the decision was based on."""

    section: Handle = Field(description="Section to write.")
    expected_revision: NonNegativeInt = Field(description="Revision the participant read before deciding; 0 means "
                                                          "the section did not exist.")
    payload: dict[str, JsonValue] = Field(description="New content of the section. It replaces the old content as "
                                                      "a whole.")

    @model_validator(mode="after")
    def _rules(self):
        canonical_digest(self.payload)  # NaN and infinities have no canonical JSON form and are refused here
        return self


class Proposal(_Frozen):
    """One intent to change sections. All of its writes are applied together or not at all."""

    operation_id: OperationId = Field(description="Idempotency key minted once per intent and reused unchanged on "
                                                  "every retry.")
    participant: Handle = Field(description="Participant submitting the proposal. A handle, not an identity or an "
                                            "authority.")
    writes: tuple[SectionWrite, ...] = Field(min_length=1, max_length=MAX_WRITES,
                                             description="Sections to replace; each section at most once.")

    @model_validator(mode="after")
    def _rules(self):
        names = [w.section for w in self.writes]
        if len(set(names)) != len(names):
            raise ValueError("a proposal writes each section at most once")
        return self

    def intent_digest(self) -> str:
        """Digest of everything except the operation id, independent of the order of the writes."""
        writes = sorted((w.model_dump(mode="json") for w in self.writes), key=lambda w: w["section"])
        return canonical_digest({"participant": self.participant, "writes": writes})


class Receipt(_Frozen):
    """What happened to one proposal. Only ``applied`` changed the document, and a receipt is never an approval."""

    operation_id: OperationId = Field(description="Idempotency key of the proposal this receipt answers.")
    status: ReceiptStatus = Field(description="Outcome. Only applied changes the document; see the receipt statuses.")
    document_version: NonNegativeInt = Field(description="Version produced (applied, replayed) or the current "
                                                         "version (otherwise); 0 when no document exists.")
    sections: tuple[Handle, ...] = Field(default=(), description="Sections that caused a stale or not_owner outcome.")
    violations: tuple[str, ...] = Field(default=(), description="Identifiers of the invariants a refused proposal "
                                                                "would break.")
    backed_up: bool = Field(default=False, description="True when the reported version is known to be in the backup.")


class BackupReceipt(_Frozen):
    """One document version held by the backup. A backup is a copy for recovery, never the authority."""

    state_id: UUID = Field(description="Shared state the backup belongs to.")
    version: PositiveInt = Field(description="Document version held.")
    digest: Digest = Field(description="Digest of that document version.")
    sequence: PositiveInt = Field(description="Position in the backup's own history. It can lag the document version.")
    stored: bool = Field(description="False when this exact version was already held (idempotent no-op).")


class ReconcileReport(_Frozen):
    """Comparison of the store, which is the authority, with the backup, which is a copy."""

    status: Literal["empty", "in_sync", "copy_behind", "authority_missing", "diverged"] = Field(
        description="empty: neither holds a document. in_sync: same version and digest. copy_behind: the backup "
                    "lags. authority_missing: only the backup holds a document. diverged: the backup is ahead or "
                    "differs.")
    store_version: NonNegativeInt = Field(description="Version in the store; 0 when the store is empty.")
    backup_version: NonNegativeInt = Field(description="Version in the backup; 0 when the backup is empty.")
    unbacked_versions: NonNegativeInt = Field(description="Committed versions the backup does not hold yet: the "
                                                          "obligation the service bounds.")


CONTRACTS = (Section, LedgerEntry, SharedStateDocument, SectionWrite, Proposal, Receipt, BackupReceipt,
             ReconcileReport)
