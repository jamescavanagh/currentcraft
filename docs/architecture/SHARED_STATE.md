---
title: Shared state
version: 0.1.0
status: candidate
tags: [currentcraft, architecture, shared-state, safeguards]
---

# Shared state

> [!warning] Status: candidate
> Implemented for review with synthetic tests only; not release accepted. No participant adapter ships here, nothing was run against PostgreSQL, and the file store is claimed for a local POSIX file system only.

One versioned JSON document that several working surfaces read and propose changes to. A working surface, called a **participant**, can be a work-tracker artifact, a script or a service. The document lives in one JSON file, and every committed version is copied into the persistence layer.

The slice exists so that domain code does not rebuild eight protections each time it shares state. The domain supplies rules: a predicate, an owner, a bound. The kernel applies them in one place. Why each protection is needed, and where the rest of the architecture stands on it, is in [Failure semantics](FAILURE_SEMANTICS.md).

## Words

| Word | Meaning here |
| --- | --- |
| document | One committed version of the shared state: sections, their revisions and a ledger of applied proposals. |
| section | A named part of the document. Exactly one participant owns it. |
| participant | An opaque handle for a working surface. Never a person, an identity or an authority. |
| proposal | One intent to replace whole sections, with a key minted once and the revisions the decision was based on. |
| receipt | What happened to a proposal. Only `applied` changed the document. A receipt is never an approval. |
| store | The authority for the document: one JSON file. |
| backup | A copy of committed versions in the persistence layer. It follows the store and never leads it. |
| state invariant | A condition that must hold in every committed document. It is not the "invariant reading" of the invariance work, which is about the symmetry of a measurement. |

## Eight safeguards

| Failure | Safeguard | Kernel name | The domain supplies |
| --- | --- | --- | --- |
| Reasonable writes add up to a state that should not exist | invariants | `Invariant`, `InvariantSet` | a predicate over the document |
| A lost reply makes "once" arrive twice | idempotency | `IdempotencyLedger` | nothing; the participant mints `operation_id` once per intent |
| A change stops halfway | atomicity | `transition`, one compare-and-swap in the store | nothing |
| A write rests on an old read | optimistic concurrency | `stale_names`, `expected_revision` | nothing |
| Work is accepted faster than it is discharged | backpressure | `admit`, `BoundedInbox`, `max_unbacked_versions` | the bounds |
| Two copies disagree and nobody may decide | state ownership | `OwnershipMap`, `compare_copy` | one owner per section |
| A value changes after it was read | immutability | `Snapshot`, canonical bytes and digests | nothing |
| Work outlives the request that started it | structured concurrency | `WorkScope` | a deadline, and explicit hand-offs |

`safeguards.py` is pure Python and imports no slice, so another slice can use one safeguard without the document. The domain layer never imports the kernel: a domain module exports a plain predicate, and the composition root wraps it in an `Invariant`.

## One path for every write

`SharedStateService.submit` checks in a fixed order and stops at the first refusal:

1. **Lifetime.** A closed or expired scope gets `scope_closed`.
2. **Idempotency.** A key already in the ledger with the same content gets `replayed` and the first outcome. The same key with other content gets `key_reuse`.
3. **Ownership.** A write to a section the participant does not own gets `not_owner`.
4. **Revision.** An `expected_revision` behind the current one gets `stale`. Nothing is merged.
5. **Admission.** If the backup is `max_unbacked_versions` behind, the proposal gets `overloaded`.
6. **Candidate.** The next version is built aside. The current document is never modified.
7. **Invariants.** A candidate that breaks a rule gets `invariant_violation` with the rule ids.
8. **Commit.** One compare-and-swap replaces the whole document. If another writer won, the proposal is judged again against the new document, at most `max_commit_attempts` times, then `overloaded`.

After a commit the version is copied to the backup. If that copy fails, the write stays committed, the receipt says `backed_up: false`, and step 5 holds new work once the bound is reached.

A retry older than the ledger window is not applied twice: its `expected_revision` is behind by then, so it gets `stale`.

## Example

```python
>>> from datetime import datetime, timezone
>>> from uuid import UUID
>>> from app.application.shared_state import Invariant, OwnershipMap, Proposal, SectionWrite, SharedStateService
>>> from app.infrastructure.shared_state import MemoryStateStore
>>> def balanced(document):
...     stock = document.section("stock")
...     return stock is None or stock.payload["available"] + stock.payload["reserved"] == stock.payload["total"]
>>> service = SharedStateService(
...     MemoryStateStore(), state_id=UUID(int=1), ownership=OwnershipMap({"stock": "artifact.stock"}),
...     invariants=[Invariant("stock.balanced", "available + reserved = total", balanced)])
>>> def propose(key, revision, available, reserved, total):
...     payload = {"available": available, "reserved": reserved, "total": total}
...     write = SectionWrite(section="stock", expected_revision=revision, payload=payload)
...     return Proposal(operation_id=key, participant="artifact.stock", writes=(write,))
>>> now = datetime(2026, 12, 12, tzinfo=timezone.utc)
>>> first = propose("op-0001-reserve", 0, 41, 11, 52)
>>> service.submit(first, now).status
'applied'
>>> service.submit(first, now).status
'replayed'
>>> service.submit(propose("op-0002-late", 0, 30, 22, 52), now).status
'stale'
>>> refused = service.submit(propose("op-0003-drift", 1, 41, 17, 52), now)
>>> refused.status, refused.violations
('invariant_violation', ('stock.balanced',))
>>> service.read().version
1

```

The second call is the retry after a lost reply. The third decided on a read that was already old. The fourth is the drifted stock record, 41 available and 17 reserved against a total of 52, and it never reaches the file.

## Participants

A participant never writes the file. It reads a copy, builds a proposal and waits for a receipt. `exchange(service, channel, at, scope=...)` runs one bounded round for one participant through a `ParticipantChannel`: pull its proposals, submit each in order, push the document and the receipts back. A channel speaks only for its own participant.

Delivery is at least once. The participant keeps a proposal until it holds a receipt, and reacts like this:

| Receipt | The participant |
| --- | --- |
| `applied`, `replayed` | is done and drops the proposal. |
| `overloaded`, `scope_closed` | sends the same proposal again later, with the same `operation_id`. |
| `stale` | reloads, decides again, and mints a new `operation_id` for the new intent. |
| `not_owner`, `invariant_violation`, `key_reuse` | does not resend it unchanged. Something has to be corrected first. |

In an artifact that runs in a browser, building a proposal is about this much code:

```javascript
// One intent, one key. Keep the proposal until a receipt arrives, and resend it unchanged.
function propose(participant, document, section, payload) {
  const held = document.sections.find((s) => s.name === section);
  return {
    operation_id: crypto.randomUUID(),
    participant,
    writes: [{ section, expected_revision: held ? held.revision : 0, payload }],
  };
}
```

How proposals and receipts travel between a real working surface and the service is an adapter concern. No such adapter ships in this repository.

## Store and backup

`JsonFileStateStore` keeps the document in one file of plain, sorted JSON. A commit writes a temporary file beside it, flushes it to disk and renames it over the target, under an advisory lock, so a reader sees the old document or the new one. The file and its lock are created with mode 0600. A file that is not a valid document, was edited by hand, or exceeds the byte budget is refused as `CorruptState`, and the message never repeats stored content.

`AggregateStateBackup` stores each backed-up version as one aggregate version (`shared_state`, payload schema `shared-state-v1`) through `UnitOfWork.aggregates`, so the persistence layer keeps the full history.

> [!important] No transaction spans the file and the database
> The file is the authority and the backup is a copy. A crash between a commit and its copy leaves the backup behind, by at most `max_unbacked_versions` versions. That number is the recovery point.

`reconcile()` compares the two and changes nothing. It reports `empty`, `in_sync`, `copy_behind`, `authority_missing` or `diverged`. `restore()` fills an empty store from the backup and refuses to replace a store that holds anything. A backup that is ahead of the store, or differs from it, is `diverged`, and no code picks a winner.

## Limits

| Limit | Default |
| --- | --- |
| Sections in a document | 256 |
| Writes in a proposal | 16 |
| Ledger window | 256 applied proposals |
| Canonical document size | 1 MiB (`state.size_budget`) |
| File size | 4 MiB (`state.store_budget`) |
| Commit attempts | 3 |
| Proposals per exchange | 16 |

## Acceptance tests

`tests/test_shared_state.py` has one class per safeguard, and each test reproduces the failure before it shows the protection: `Invariants`, `Idempotency`, `Atomicity`, `OptimisticConcurrency`, `Backpressure`, `StateOwnership`, `Immutability`, `StructuredConcurrency`. `Adapters` covers the file store and the backup, `Contracts` runs the example above, and `Layering` keeps the application slice free of files and drivers.

`scripts/gen_shared_state_docs.py` writes the contract reference and one JSON Schema per contract. Its outputs are not committed yet; see the [change record](../changes/SHARED_STATE.md).

## Not claimed

- No participant adapter, HTTP route, composition root or migration.
- Not run against PostgreSQL or the DuckDB stand-in. The backup is tested on the in-memory unit of work only.
- Not safe on network shares or sync-client folders, where a rename may not be atomic and advisory locks may not be honoured.
- `WorkScope` is cooperative. It cannot interrupt a running call.
- A participant handle is not authenticated here. Ownership says who may write a section. It is not authority to release work.
- Python cannot freeze nested data. Stability comes from fresh decoding and digests, which detect a change in a stored or submitted value and do not prevent one in the holder's own copy.
