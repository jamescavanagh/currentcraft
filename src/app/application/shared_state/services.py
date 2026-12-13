"""Shared-state use cases: submit a proposal, back the document up, reconcile, restore, exchange with a participant.

Every write takes one path in one order, so each failure has exactly one place where it is stopped:
lifetime, idempotency, ownership, revision, admission, candidate, invariants, one atomic commit.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Optional
from uuid import UUID

from .contracts import (BackupReceipt, LedgerEntry, Proposal, Receipt, ReconcileReport, Section,
                        SharedStateDocument)
from .ports import (CorruptState, DocumentTooLarge, ParticipantChannel, StaleDocument, StateBackup, StateDiverged,
                    StateStore)
from .safeguards import (IdempotencyLedger, Invariant, InvariantSet, OwnershipMap, Snapshot, TransitionRefused,
                         WorkScope, admit, canonical_bytes, canonical_digest, compare_copy, stale_names, transition)


SIZE_BUDGET = "state.size_budget"
STORE_BUDGET = "state.store_budget"
"""Built-in invariant ids: the canonical size bound of the service, and the byte budget of the store behind it."""


def size_budget(max_bytes: int) -> Invariant[SharedStateDocument]:
    """Built-in invariant: the canonical document stays within ``max_bytes``, so it stays cheap to read and rewrite."""
    if type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("max_bytes must be a positive integer")
    return Invariant(SIZE_BUDGET, f"canonical document is at most {max_bytes} bytes",
                     lambda document: len(canonical_bytes(document.model_dump(mode="json"))) <= max_bytes)


def encode_document(document: SharedStateDocument) -> Snapshot:
    """Canonical snapshot of a document for a store adapter.

    The document is validated again from its own bytes, so one whose payload was changed in place after it was built
    is refused here instead of being stored.
    """
    try:
        snapshot = Snapshot.of(document.model_dump(mode="json"))
        SharedStateDocument.model_validate(snapshot.value())
    except ValueError:
        raise CorruptState("document does not validate; it was changed after it was built") from None
    return snapshot


def check_successor(current: Optional[SharedStateDocument], document: SharedStateDocument,
                    expected_version: int) -> None:
    """Compare-and-swap rule every store adapter applies while it holds its lock.

    An empty store accepts a first version or a restored head. A store that holds a document accepts only its direct
    successor: same state, next version, parent digest equal to the held document's digest.
    """
    held = current.version if current else 0
    if held != expected_version:
        raise StaleDocument(f"expected version {expected_version}, store holds {held}")
    if current is not None and (document.state_id != current.state_id or document.version != held + 1
                                or document.parent_digest != current.digest()):
        raise ValueError("document is not the direct successor of the stored version")


def check_copy(held: Optional[SharedStateDocument], document: SharedStateDocument) -> bool:
    """Rule every backup adapter applies before it stores a version. True: store it. False: this exact version is
    already held, so storing it again is a no-op.

    A copy only moves forward along the authority's own history. It refuses a version at or behind the one it holds
    when the content differs, and a direct successor whose parent digest is not the digest of the held version. A
    copy that skipped versions cannot be checked link by link; ``reconcile`` reports it as ``copy_behind``.
    """
    if held is None:
        return True
    if held.state_id != document.state_id:
        raise StateDiverged("backup holds a different shared state")
    if held.version == document.version and held.digest() == document.digest():
        return False
    if held.version >= document.version:
        raise StateDiverged("backup is at or ahead of this version with different content")
    if held.version == document.version - 1 and held.digest() != document.parent_digest:
        raise StateDiverged("backup holds a different predecessor of this version")
    return True


class SharedStateService:
    """Applies proposals to one shared-state document.

    One instance serves one process. Writers in other processes are kept apart by the store's compare-and-swap, not
    by this object. Nothing here authenticates a participant or grants authority: a write is a write, never a gate
    decision, a release or an approval.
    """

    def __init__(self, store: StateStore, *, state_id: UUID, ownership: OwnershipMap,
                 invariants: Iterable[Invariant[SharedStateDocument]] = (), ledger_window: int = 256,
                 backup: Optional[StateBackup] = None, max_unbacked_versions: Optional[int] = None,
                 max_document_bytes: int = 1_048_576, max_commit_attempts: int = 3):
        if (backup is None) != (max_unbacked_versions is None):
            raise ValueError("a backup needs max_unbacked_versions, and the bound needs a backup")
        if max_unbacked_versions is not None:
            admit(0, max_unbacked_versions)
        if type(max_commit_attempts) is not int or max_commit_attempts < 1:
            raise ValueError("max_commit_attempts must be a positive integer")
        IdempotencyLedger(window=ledger_window)
        self._store = store
        self._state_id = state_id
        self._ownership = ownership
        self._invariants = InvariantSet((size_budget(max_document_bytes), *invariants))
        self._ledger_window = ledger_window
        self._backup = backup
        self._max_unbacked = max_unbacked_versions
        self._max_commit_attempts = max_commit_attempts
        self._watermark = 0
        self._watermark_known = False

    @property
    def state_id(self) -> UUID:
        return self._state_id

    @property
    def has_backup(self) -> bool:
        return self._backup is not None

    def read(self) -> Optional[SharedStateDocument]:
        """The current document, decoded fresh for this caller."""
        return self._load()

    def submit(self, proposal: Proposal, at: datetime, scope: Optional[WorkScope] = None) -> Receipt:
        """Apply one proposal or say why not. Only ``applied`` changes the document."""
        if at.tzinfo is None:
            raise ValueError("at must be timezone-aware")
        version = 0
        for _ in range(self._max_commit_attempts):
            current = self._load()
            version = current.version if current else 0
            # structured concurrency: no write after the lifetime of the work has ended
            if scope is not None and not scope.is_open(at):
                return self._receipt(proposal, "scope_closed", version)
            # idempotency: a retry of an applied intent is answered, never applied again
            applied = current.ledger if current else ()
            ledger = IdempotencyLedger(((e.operation_id, e.intent_digest, e) for e in applied),
                                       window=self._ledger_window)
            seen = ledger.decide(proposal.operation_id, proposal.intent_digest())
            if seen.kind == "replay":
                return self._receipt(proposal, "replayed", seen.result.version)
            if seen.kind == "key_reuse":
                return self._receipt(proposal, "key_reuse", version)
            # state ownership: only the owner of a section may write it
            foreign = tuple(sorted(w.section for w in proposal.writes
                                   if not self._ownership.may_write(proposal.participant, w.section)))
            if foreign:
                return self._receipt(proposal, "not_owner", version, sections=foreign)
            # optimistic concurrency: the decision must rest on the revisions as they are now
            stale = stale_names(current.revisions() if current else {},
                                {w.section: w.expected_revision for w in proposal.writes})
            if stale:
                return self._receipt(proposal, "stale", version, sections=stale)
            # backpressure: take on a new obligation only while the backup is within its bound
            if not self._admits(version):
                return self._receipt(proposal, "overloaded", version)
            # atomicity and invariants: build the whole next version aside, check it, commit it in one step
            try:
                step = lambda held: self._next(held, proposal, ledger, at)  # noqa: E731
                candidate = transition(current, (step,), self._invariants)
            except TransitionRefused as refused:
                return self._receipt(proposal, "invariant_violation", version, violations=refused.violations)
            try:
                self._store.commit(candidate, expected_version=version)
            except StaleDocument:
                continue  # another writer committed first: reload and judge the proposal against what is there now
            except DocumentTooLarge:
                return self._receipt(proposal, "invariant_violation", version, violations=(STORE_BUDGET,))
            return Receipt(operation_id=proposal.operation_id, status="applied", document_version=candidate.version,
                           backed_up=self._write_through(candidate, at))
        return self._receipt(proposal, "overloaded", version)

    def refuse(self, proposal: Proposal, status: str, sections: tuple[str, ...] = ()) -> Receipt:
        """Answer a proposal without evaluating it, for example one that arrived on another participant's channel."""
        if status in ("applied", "replayed"):
            raise ValueError("a refusal cannot report a write")
        current = self._load()
        return self._receipt(proposal, status, current.version if current else 0, sections=sections)

    def back_up(self, at: datetime) -> Optional[BackupReceipt]:
        """Copy the current document to the backup. Safe to repeat: a version already held is a no-op."""
        backup = self._require_backup()
        current = self._load()
        if current is None:
            return None
        receipt = backup.put(current, at)
        self._watermark, self._watermark_known = current.version, True
        return receipt

    def reconcile(self) -> ReconcileReport:
        """Compare the store with the backup. Reports; changes nothing."""
        backup = self._require_backup()
        current, head = self._load(), backup.head(self._state_id)
        store_version, backup_version = (current.version if current else 0), (head.version if head else 0)
        consistent = True
        if current is not None and head is not None:
            if backup_version == store_version:
                consistent = head.digest == current.digest()
            elif backup_version == store_version - 1:
                consistent = head.digest == current.parent_digest
        self._watermark, self._watermark_known = backup_version, True
        return ReconcileReport(status=compare_copy(store_version, backup_version, consistent),
                               store_version=store_version, backup_version=backup_version,
                               unbacked_versions=max(store_version - backup_version, 0))

    def restore(self) -> SharedStateDocument:
        """Fill an empty store from the backup's latest version.

        Refused when the store holds anything: replacing existing state with a copy is a decision for a person, not
        a recovery step.
        """
        backup = self._require_backup()
        if self._load() is not None:
            raise StateDiverged("store is not empty; restore only fills an empty store")
        document = backup.latest(self._state_id)
        if document is None:
            raise ValueError("backup holds nothing to restore")
        self._store.commit(document, expected_version=0)
        self._watermark, self._watermark_known = document.version, True
        return document

    # --- internals ------------------------------------------------------------------------------------------------

    def _load(self) -> Optional[SharedStateDocument]:
        current = self._store.load()
        if current is not None and current.state_id != self._state_id:
            raise StateDiverged("store holds a different shared state")
        return current

    def _require_backup(self) -> StateBackup:
        if self._backup is None:
            raise ValueError("no backup configured")
        return self._backup

    def _receipt(self, proposal: Proposal, status: str, version: int, *, sections: tuple[str, ...] = (),
                 violations: tuple[str, ...] = ()) -> Receipt:
        return Receipt(operation_id=proposal.operation_id, status=status, document_version=version, sections=sections,
                       violations=violations, backed_up=self._backup is not None and 0 < version <= self._watermark)

    def _next(self, current: Optional[SharedStateDocument], proposal: Proposal, ledger: IdempotencyLedger,
              at: datetime) -> SharedStateDocument:
        sections = {s.name: s for s in (current.sections if current else ())}
        for write in proposal.writes:
            sections[write.section] = Section(name=write.section, owner=proposal.participant,
                                              revision=write.expected_revision + 1, payload=write.payload,
                                              payload_digest=canonical_digest(write.payload))
        version = (current.version if current else 0) + 1
        digest = proposal.intent_digest()
        entry = LedgerEntry(operation_id=proposal.operation_id, intent_digest=digest,
                            participant=proposal.participant, version=version)
        entries = ledger.record(proposal.operation_id, digest, entry).entries
        return SharedStateDocument(state_id=self._state_id, version=version,
                                   parent_digest=current.digest() if current else None, committed_at=at,
                                   sections=tuple(sections[name] for name in sorted(sections)),
                                   ledger=tuple(result for _, _, result in entries))

    def _admits(self, version: int) -> bool:
        if self._backup is None:
            return True
        if not self._watermark_known or version - self._watermark >= self._max_unbacked:
            self._refresh_watermark()  # the copy may have caught up elsewhere: look once before refusing
        if self._watermark > version:
            raise StateDiverged("backup is ahead of the store")
        return admit(version - self._watermark, self._max_unbacked).admitted

    def _refresh_watermark(self) -> None:
        try:
            head = self._backup.head(self._state_id)
        except Exception:  # noqa: BLE001 - the copy is unreachable: keep the last known mark, which only under-counts
            return
        self._watermark, self._watermark_known = (head.version if head else 0), True

    def _write_through(self, document: SharedStateDocument, at: datetime) -> bool:
        if self._backup is None:
            return False
        try:
            self._backup.put(document, at)
        except Exception:  # noqa: BLE001 - the document is committed; the copy is behind and the bound holds new work
            return False
        self._watermark, self._watermark_known = document.version, True
        return True


def exchange(service: SharedStateService, channel: ParticipantChannel, at: datetime, *, scope: WorkScope,
             limit: int = 16) -> tuple[Receipt, ...]:
    """One bounded exchange with one participant: pull its proposals, submit each in order, push the document and the
    receipts back.

    Nothing starts in a closed scope. A channel speaks only for its own participant, so a proposal that names another
    one is answered ``not_owner`` without being evaluated. Delivery is at least once: if the push is lost the
    participant sends the same proposals again and they are answered ``replayed``. A version that was applied but not
    yet backed up is recorded as a hand-off, because that backup has to outlive this exchange.
    """
    scope.require_open(at)
    receipts = []
    for proposal in channel.pull(limit)[:limit]:
        if proposal.participant != channel.participant:
            receipts.append(service.refuse(proposal, "not_owner", tuple(sorted(w.section for w in proposal.writes))))
        else:
            receipts.append(service.submit(proposal, at, scope=scope))
    unbacked = [r.document_version for r in receipts if r.status == "applied" and not r.backed_up]
    if unbacked and service.has_backup and scope.is_open(at):
        scope.hand_off(f"backup:{service.state_id}:{max(unbacked)}")
    channel.push(service.read(), tuple(receipts))
    return tuple(receipts)
