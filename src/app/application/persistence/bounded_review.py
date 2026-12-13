"""Deletion review intake with a bound on what waits for a reviewer. No storage operations.

Design source: docs/architecture/SAFEGUARD_ADOPTION.md. Wraps DeletionReviewGate without changing it: a request is
accepted only while the review queue is under its bound; decisions and checks always pass through, because they
drain the queue. No adapter in this repository counts pending reviews yet, so the reading is an injected port.
"""
from datetime import datetime, timedelta

from app.application.common.waiting import WaitingBound, WaitingWorkPort, WaitingWorkRefused, admit_waiting

from .deletion_review import DeletionReviewGate

REVIEW_QUEUE = "storage.deletion_review"
"""Queue name asked of the WaitingWorkPort. Equal to the aggregate type the gate stores reviews under."""


class BoundedDeletionReviewGate:
    """Same calls as DeletionReviewGate. ``request`` raises WaitingWorkRefused before the gate is touched.

    The bound is checked before the review is stored, not in the same transaction, so requests that arrive together
    can exceed it by the number that arrive together. It limits growth; it is not an exact cap.
    """

    def __init__(self, gate: DeletionReviewGate, backlog: WaitingWorkPort, bound: WaitingBound):
        self.gate, self.backlog, self.bound = gate, backlog, bound

    def request(self, object_ref, requester, reason, at: datetime, ttl=timedelta(hours=24)):
        reading = self.backlog.reading(REVIEW_QUEUE)
        if reading.queue != REVIEW_QUEUE:
            raise ValueError("the reading is for a different queue")
        decision = admit_waiting(reading, self.bound, at)
        if not decision.admitted:
            raise WaitingWorkRefused(decision)
        return self.gate.request(object_ref, requester, reason, at, ttl)

    def decide(self, review_id, reviewer, approve, reason, at):
        return self.gate.decide(review_id, reviewer, approve, reason, at)

    def check_review(self, review_id, at):
        return self.gate.check_review(review_id, at)
