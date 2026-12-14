# Change record: bound on work that waits for a person

Design source: [Safeguard adoption](../architecture/SAFEGUARD_ADOPTION.md), adoption 4.

## Implemented

- `app.application.common.waiting`: `WaitingReading`, `WaitingBound`, `WaitingDecision`, `WaitingWorkRefused`, `WaitingWorkPort`, `admit_waiting`. Pure Python.
- `app.application.persistence.bounded_review.BoundedDeletionReviewGate`: wraps `DeletionReviewGate`; a request is refused before the gate is touched when the queue is full, not draining, or cannot be read currently. Decisions and checks pass through.
- `tests/test_waiting_work.py`: reproduces the plain gate accepting 25 requests with no signal, then covers the bound, resumption after a decision, a queue that is not draining, an old or future reading, pass-through of decisions when full, and the gate's own refusals.

## Not claimed

- No adapter counts pending reviews. The reading is an injected port, tested with a synthetic counter. The wrapper is not wired into any composition root or HTTP route.
- The bound is not exact under concurrent requests: it is read before the review is stored, outside that transaction.
- No bound was chosen for any real queue. Label, candidate and hold queues are not wrapped.
- `DeletionReviewGate` itself is unchanged and still accepts without limit when used directly.
