---
title: Safeguard adoption
version: 0.1.0
status: candidate
tags: [currentcraft, architecture, safeguards, persistence]
---

# Safeguard adoption

> [!warning] Status: candidate
> Design for moving the eight safeguards out of the shared-state slice and applying them to code that already exists. Each adoption below is `proposed` until its change record exists under `docs/changes/`, and `candidate` once it does. Synthetic tests only. Nothing here was run against PostgreSQL.

[Failure semantics](FAILURE_SEMANTICS.md) read the architecture against eight failures and listed where it had no protection. [Shared state](SHARED_STATE.md) built the protections once, for one document. This page takes them to the rest of the application layer, one small change at a time. Each change reproduces the failure in a test before it shows the protection.

## Adoptions

| # | Failure | Where | Change | Change record |
| --- | --- | --- | --- | --- |
| 1 | The protections exist but only one slice can reach them | `app.application.common.safeguards` | The kernel moves to the shared package. The old path re-exports it. | `docs/changes/COMMON_SAFEGUARDS.md` |
| 2 | A frozen contract changes after a holder has read it | `app.application.common.contracts` | The docstring of `_Frozen` states what is frozen. Tests show the gap and the `Snapshot` that closes it. | `docs/changes/COMMON_SAFEGUARDS.md` |
| 3 | One command id answers two different requests | `app.application.persistence.services.run_once` | An optional request fingerprint is bound to the id in the same transaction. | `docs/changes/COMMAND_FINGERPRINT.md` |
| 4 | Requests for review are accepted without limit | `app.application.common.waiting`, `app.application.persistence.bounded_review` | Intake reads how much waits and refuses at a bound. | `docs/changes/WAITING_WORK.md` |

## 1. Kernel in the shared package

`app.application.common.safeguards` holds the kernel unchanged: pure Python, no Pydantic, no import from any slice. `app.application.shared_state.safeguards` stays as a compatibility path that re-exports the same objects and holds no logic. New code imports from the shared package.

The domain layer still imports none of it. A domain module exports a plain predicate, owner or bound, and the application layer wraps it.

## 2. What a frozen contract freezes

`_Frozen` rejects unknown fields and refuses reassignment of a field. It does not freeze what a field holds. A `dict` or `list` field can be changed in place by any holder, and an instance that holds one cannot be hashed. The earlier docstring said "instances are hashable values", which is true only for contracts without container fields.

The behaviour of `_Frozen` does not change here: making every contract deep-frozen would change many generated schemas and is a separate decision. The rule for now is: when an observation must not change after it is read, hold `Snapshot.of(model.model_dump(mode="json"))` or compare `canonical_digest` values.

## 3. Command key bound to its request

`run_once` returned the first outcome for any replay of a command id and compared nothing. A caller that reused an id for a different request was told the first request's outcome, as if its own request had been applied.

`run_once` takes an optional `fingerprint`, a SHA-256 over the canonical JSON form of the command type and the request (`request_fingerprint`).

| Call | Stored state | Result |
| --- | --- | --- |
| new id, with fingerprint | none | action runs; command and binding commit together |
| same id, same type, same fingerprint | bound | first outcome returned; nothing runs |
| same id, different type or fingerprint | bound | `CommandKeyReuse`; nothing runs |
| same id, with fingerprint | recorded without a binding | `CommandKeyReuse`; nothing runs, because the first request cannot be compared |
| any id, no fingerprint | any | behaves as before; compares nothing |

The binding is a versioned aggregate of type `command.binding`, saved through the existing aggregate repository in the unit of work that records the command. Its id is a version 5 UUID of the command id under a fixed namespace, so it is opaque and never drifts. No table or migration is added.

Limits. A caller that passes no fingerprint keeps the old behaviour, so the protection is opt-in until the coordinator makes it required. The fingerprint proves the request is the same, not that the caller is. The P4 admission design still needs its own scoped key and is not implemented by this.

## 4. Bound on work that waits for a person

Review queues had no bound and no reading of how long the oldest item had waited. A queue absorbs a burst; it does not add reviewers. Accepting a request creates an obligation that only a person can discharge.

`app.application.common.waiting` gives the application layer four plain things: a `WaitingReading` (queue, count, when the oldest item started waiting, when this was observed), a `WaitingBound` (most that may wait, optional longest wait, how old a reading may be), `admit_waiting`, and a `WaitingWorkPort` that an adapter implements.

| Reading | Decision |
| --- | --- |
| observed more than `max_reading_age` ago, or in the future | refused, `stale_reading` |
| count at or above `max_waiting` | refused, `full` |
| `max_age` set and the oldest item has waited longer | refused, `stalled` |
| otherwise | admitted, `ok` |

`BoundedDeletionReviewGate` wraps the deletion review gate without changing it. A request is refused with `WaitingWorkRefused` before the gate is touched. Decisions and checks always pass through, because they drain the queue.

Limits. No adapter in this repository counts pending reviews: the aggregate repository has no listing by type, so the reading is an injected port and the wrapper is not wired into any composition root. The bound is read before the review is stored and not in the same transaction, so requests that arrive together can exceed it by the number that arrive together. A refusal is not a decision about the object. `stalled` stops intake when the people side is not draining; whether that is the right policy for a given queue is a decision, so `max_age` is optional.

## Not adopted yet

| Failure | What is missing |
| --- | --- |
| Partial completion across the database and the broker, or the blob store | Crash-point tests at the commit and acknowledge, outbox and relay, and blob and publish boundaries. |
| Work that outlives its request | A lifetime and cancellation protocol for thread-pool calls in the HTTP routes and for consumer loops. |
| Impossible state across records | A registry of state invariants that span more than one record. |
| Two copies that both decide | A declared owner for each section of state that a work tracker can also edit. |

## Decisions for the coordinator

1. Whether `fingerprint` becomes required on `run_once`, and from which version.
2. Whether `_Frozen` becomes deep-frozen, with the schema changes that follow.
3. The bound and longest wait for each review queue, and who is told when intake stops.
4. Whether the aggregate repository gains a listing by type so that a real `WaitingWorkPort` can be written.
5. When the compatibility path `app.application.shared_state.safeguards` is removed.
