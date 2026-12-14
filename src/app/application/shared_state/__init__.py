"""Shared state: one versioned JSON document that participants read and propose changes to, with eight safeguards.

Design source: docs/architecture/SHARED_STATE.md. No files, drivers or arrays here; adapters live in
app.infrastructure.shared_state.
"""

from .contracts import (CONTRACTS, MAX_SECTIONS, MAX_WRITES, RECEIPT_STATUS_MEANINGS, SCHEMA_VERSION,  # noqa: F401
                        BackupReceipt, LedgerEntry, Proposal, Receipt, ReceiptStatus, ReconcileReport, Section,
                        SectionWrite, SharedStateDocument)
from .ports import (CorruptState, DocumentTooLarge, ParticipantChannel, StaleDocument, StateBackup,  # noqa: F401
                    StateDiverged, StateStore)
from .safeguards import (SAFEGUARDS, Admission, BoundedInbox, IdempotencyLedger, Invariant, InvariantSet,  # noqa: F401
                         LedgerDecision, OwnershipMap, ScopeClosed, ScopeReport, Snapshot, TransitionRefused,
                         WorkScope, admit, canonical_bytes, canonical_digest, compare_copy, stale_names, transition)
from .services import (SIZE_BUDGET, STORE_BUDGET, SharedStateService, check_copy, check_successor,  # noqa: F401
                       encode_document, exchange, size_budget)

TENSOR_CONTRACTS = ()
