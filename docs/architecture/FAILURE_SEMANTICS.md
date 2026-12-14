---
title: Failure semantics
version: 0.1.0
status: proposed
tags: [currentcraft, architecture, review, safeguards]
---

# Failure semantics

> [!warning] Status: proposed
> A reading of the repository at commit `c830be0` against eight failure classes. Analysis and proposals only. It changes no behaviour and accepts nothing. Quotes and test names were read from source. Nothing was executed for this page except the tests of the [shared-state slice](SHARED_STATE.md).

## The question

The pre-V1 architectural review of 2026-12-10 compared what the pages claim with what the code builds. Its findings were about authority, lenses, delivery under failure and the width of the surface, and its second round tabulated invariance claims. Both rounds describe the system when things happen once and in order.

This page asks what each part does when that stops being true: a reply is lost, two writers overlap, work arrives faster than it is cleared, a value changes after it was read, or work outlives the request that started it. Each of the eight classes below has a name because it has caused the same failure often enough.

## Reading at `c830be0`

| Class | Protects | In the code today | Boundary and gap |
| --- | --- | --- | --- |
| Invariants | valid state | Validators on contracts (`DomainObject`, `AdapterResult`, `EventEnvelope`, `DurableConsumerSpec`), the release-ladder `TRANSITIONS` table with `apply_move` and `replay`, and a SQL check that `reserved <= on_hand`. | Each rule sits beside the type it guards. There is no list of state invariants that span records. |
| Idempotency | one intended effect | `run_once`, the content-hash `event_id` of `make_event`, `IngestRing.append`, first-receipt selection for intake, the worker inbox key, and JetStream message ids with a duplicate window. | Mostly a property of the consumer, keyed on content. The [P4 integration plan](P4_INTEGRATION.md) already notes that the prior-outcome shortcut of `run_once` "does not compare fingerprints". |
| Atomicity | coherent transition | One unit of work is one transaction, and the outbox is written inside it. | [JetStream](JETSTREAM.md): "No atomic transaction spans PostgreSQL and NATS." [HTTP documents](HTTP_DOCUMENTS.md): "Failed publishing may leave an unreferenced blob; introduce no auto-deletion." The boundaries are stated. Crash-point tests across them are still missing, as the review found. |
| Optimistic concurrency | decisions based on current state | `save(record, expected_version)` raises `VersionConflict`, and the feature graph appends under compare-and-swap. | There is no retry or merge policy above the repository. A work tracker offers no compare-and-set at all. |
| Backpressure | bounded obligations | `IngestRing` raises `RingFull` ("Backpressure, never silent drops."), intake is bounded, JetStream discards new messages at its limits and caps pending acknowledgements, and the relay works in bounded batches. | Every bound is on a machine queue. Nothing bounds work that waits for a person: candidates, labels, holds and deletion reviews. |
| State ownership | authoritative truth | [JetStream](JETSTREAM.md): PostgreSQL "remains authoritative for committed objects, versions, inbox processing and reservations". [Persistence](PERSISTENCE.md): a work tracker is "a **projection** of committed outbox events, never the authority". | True while a work tracker only displays. Not true once people enter data in it. |
| Immutability | stable observation | Frozen contracts, a pinned snapshot provider, and deep copies in the in-memory unit of work. | `_Frozen` freezes the top level. A `dict` payload can still change in place, and a model that holds one is not hashable although the base class says instances are. |
| Structured concurrency | bounded lifetime of work | Heartbeat tasks in `messaging/durable.py` are cancelled when processing ends, the utility runtime has a cooperative wall budget, and intake never returns 202 "without confirmed durable publish". | No task group was found. The `run_in_threadpool` calls in the HTTP routes have no cancellation protocol. |

Tests that already hold these lines include `test_no_path_reaches_executable_without_authority`, `test_run_once_applies_a_command_once`, `test_failed_command_leaves_nothing`, `test_aggregate_compare_and_swap_and_exact_decimals`, `test_full_ring_with_uncommitted_oldest_raises` and `test_outbox_publish_failure_never_marks_sent`.

## What the review's two layers did not carry

**Words.** The review's vocabulary has terms for the delivery side: idempotent consumer, at-least-once delivery, exactly-once semantics, duplicate window, transactional outbox, dual-write problem, consistency boundary, eventual consistency and single source of truth. It has no term for atomicity, optimistic concurrency, backpressure, immutability or structured concurrency. "Invariant" appears only in the symmetry sense of the invariance matrix. A condition that must hold in every committed state needs its own name, and this page uses **state invariant**.

**Concepts.** The findings name authority as the least built layer and delivery as untested under failure. The invariance matrix certifies that a reading does not change under a symmetry. It does not certify that state stays valid across transitions. Those are two properties that share one word.

## Assumptions to challenge

1. **The work tracker is only a projection.** That holds for task status. It fails for data that people enter in an artifact, because that data starts there. Authority has to be declared per section of state.
2. **Invariance covers invariants.** A symmetric reading says nothing about whether two reasonable writes add up to an impossible record.
3. **Idempotency is the consumer's job.** A key that is not bound to the content of its request lets a different request ride on an old key. The intent needs the key and the fingerprint together.
4. **One unit of work is the atomic boundary.** As soon as a file, a broker or a second call is involved, the boundary is smaller than the business step, and the design has to say what happens in the gap.
5. **Version conflicts are a storage detail.** They are decisions for the caller: reload, merge or refuse. A surface without compare-and-set must propose and never write.
6. **People drain their queues.** A queue for human review with no bound and no oldest-age reading hides overload.
7. **Frozen means stable.** In Python only bytes and digests are stable. A frozen model with a mutable payload is a convention.
8. **Finished requests leave nothing running.** That is true only where the code makes it true.
9. **A handle is an identity.** A participant handle or a bearer token shows possession. Ownership of state is not authority to release work, which stays the least built layer.

## What this change adds, and what it leaves

The [shared-state slice](SHARED_STATE.md) implements the eight protections once, for one bounded case: a JSON document that several working surfaces share, backed up through the persistence ports. It changes no existing behaviour.

Proposed follow-ups, none of them done here:

- A bound and an oldest-age reading for work that waits for a person.
- A fingerprint bound to the key in `run_once`, as the P4 plan already asks.
- Crash-point tests at the stated boundaries: between commit and acknowledgement, between outbox commit and relay, and between blob write and publish.
- A registry of state invariants that span records.
- "State invariant" and the five missing terms in the glossary.
- Deep freezing or digests for payloads on `_Frozen` contracts, and a corrected docstring.
- A lifetime protocol for thread-pool work and consumer loops.

## Not claimed

- The read used file contents and code search at one commit. It is not exhaustive, and an absence reported here means "not found".
- No statement about PostgreSQL, NATS or HTTP behaviour was tested for this page.
- Nothing here is a process or security validation.
