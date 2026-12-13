"""Compatibility path. The eight safeguards live in app.application.common.safeguards; import them from there.

Kept so that code written against the first shared-state candidate keeps working. No logic belongs in this file.
"""
from ..common.safeguards import (SAFEGUARDS, Admission, BoundedInbox, IdempotencyLedger, Invariant,  # noqa: F401
                                 InvariantSet, LedgerDecision, OwnershipMap, ScopeClosed, ScopeReport, Snapshot,
                                 TransitionRefused, WorkScope, admit, canonical_bytes, canonical_digest, compare_copy,
                                 stale_names, transition)

__all__ = ["SAFEGUARDS", "Admission", "BoundedInbox", "IdempotencyLedger", "Invariant", "InvariantSet",
           "LedgerDecision", "OwnershipMap", "ScopeClosed", "ScopeReport", "Snapshot", "TransitionRefused",
           "WorkScope", "admit", "canonical_bytes", "canonical_digest", "compare_copy", "stale_names", "transition"]
