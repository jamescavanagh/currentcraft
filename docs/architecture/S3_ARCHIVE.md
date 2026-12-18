---
title: Versioned S3-compatible archive
version: 0.1.0
status: design specification; no contract, port, adapter, migration or bucket exists
tags: [currentcraft, architecture, archive, s3, persistence]
---

# Versioned S3-compatible archive

> [!warning] Status
> Design page only (docs-first step 1). Nothing here is implemented, and no store has been selected or tested. It builds on [Persistence](PERSISTENCE.md), [HTTP documents](HTTP_DOCUMENTS.md) and the [deletion review gate](DELETION_REVIEW.md), and changes none of them.

## Purpose

Keep every captured source file, and every private artifact derived from it, as an immutable, hash-pinned, versioned record that any worker on any host can read back and verify.

Today source bytes live on one local volume (`DATAMESH_BLOB_ROOT`), and the [local stack](LOCAL_COMPOSE.md) states plainly that it is not an indefinite evidence archive. This slice gives "blobs remain source authority" a durable home without tying Currentcraft to one vendor: the same port runs on any S3-compatible store, on the existing local volume, and in memory for tests.

The archive answers three questions and no others:

1. **What exactly did we receive?** The bytes, by SHA-256.
2. **Which capture of this source was it?** An ordered, hash-chained list of snapshots per source.
3. **What was produced from it?** Derived artifacts pinned to the snapshot and profiles that made them.

It does not decide which snapshot is current, whether a source is trustworthy, or whether anything may be deleted.

## Shape

```mermaid
flowchart LR
  CAP["Capture<br/>adapter, intake route or operator"] -->|"1. stream + hash"| OBJ["Object<br/>objects/sha256/aa/bb/digest"]
  OBJ -->|"2. read back and verify"| MAN["Snapshot manifest<br/>snapshots/source/seq-digest.json"]
  MAN -->|"3. one transaction"| PG[("PostgreSQL<br/>snapshot index, head, outbox")]
  PG -->|"4. after commit"| EV["archive.snapshot_recorded"]
  MAN -.->|"input pin"| DER["Derived artifact<br/>derived/snapshot/producer/digest"]
  PG -.->|"rebuildable from"| MAN
```

- **Application** (`app.application.archive`): Pydantic contracts and an array-free `ArchivePort` Protocol. No S3 client, paths, `json` or numpy.
- **Infrastructure** (`app.infrastructure.archive`): `s3`, `filesystem` and `memory` adapters behind the same contract suite. Only wiring imports a client library, lazily.
- **Authority split**: the store holds bytes and manifests. PostgreSQL holds the index and the head. The index can be rebuilt from the store; the store is never rebuilt from the index.

## Entities

| Entity | Identity | Mutable | Meaning |
| --- | --- | --- | --- |
| `ArchiveObject` | SHA-256 of the bytes | never | One exact byte string, stored once however many snapshots cite it. |
| `SnapshotManifest` | SHA-256 of its canonical JSON | never | One capture of one source: object digest, size, media type, capture time and method, source-version evidence, previous manifest digest. |
| `SourceHandle` | opaque, from a private manifest | never | Names the source. Never inferred from a filename, a path or content. |
| `DerivedManifest` | SHA-256 of its canonical JSON | never | One produced artifact: input snapshot digest, producer and version, profile digests, output object digest. |
| Head | row in PostgreSQL | by compare-and-swap | Which snapshot of a source is current. Not stored in the bucket. |

## Key layout

```text
objects/sha256/<aa>/<bb>/<digest>                         bytes
snapshots/<source_handle>/<seq:012>-<manifest_digest>.json  one per capture
derived/<snapshot_digest>/<producer>/<manifest_digest>.json one per derived artifact
```

Keys carry digests, opaque handles, fixed producer names and a sequence number. Nothing else. The original filename, source locator and upstream version token live inside the manifest body, which is private.

## Rules

**Versioning**

1. A version is a snapshot manifest. Versioning does not depend on the store's own bucket versioning.
2. Each manifest names the digest of the previous manifest for the same source. The first names none. A reader can verify the chain end to end.
3. Recapturing a source whose bytes match its current head records nothing new, matching the source-object rule in [Persistence](PERSISTENCE.md). The capture attempt is still logged.
4. Bytes that match an older, non-current snapshot are a new snapshot. Returning to old content is a new capture, not a restoration.
5. Sequence numbers are assigned by the index transaction, not by listing the bucket. Two writers racing for the same sequence surface as `VersionConflict`: reload and retry, never overwrite.

**Write path**

6. Hash while streaming. The caller may supply an expected digest; a mismatch stops the write before a manifest exists.
7. Put the object only if absent. Use a conditional put where the store supports it; otherwise check, put, then read back. Identical bytes under an existing key are a no-op. Different bytes under an existing key are an integrity failure, never an overwrite.
8. Read back size and SHA-256 after every put before writing a manifest. An ETag is never treated as a content hash.
9. Write the manifest, then commit index row, head change and outbox event in one PostgreSQL transaction. Publish `archive.snapshot_recorded` after commit.
10. A failure between steps leaves an unreferenced object or manifest. That is a candidate for the [deletion review gate](DELETION_REVIEW.md), never something the archive removes.

**Read path**

11. Every read verifies the digest before bytes are released to a caller. A mismatch raises a fixed, source-free error and is recorded.
12. Reading by source returns the head's snapshot unless a snapshot digest is given. Reading an old snapshot never changes the head.

**Store capabilities**

13. At start-up the adapter probes and records what the configured store supports: conditional put, checksum headers, bucket versioning, object lock, server-side encryption, lifecycle configuration.
14. Each deployment profile declares which capabilities it requires. A required capability that is missing fails closed. The adapter never silently degrades.
15. Bucket versioning and object lock, where present, are defence in depth against overwrite and deletion. They are not the version model and are not claimed as legal retention.
16. A lifecycle rule that expires or transitions archive objects is a start-up failure where the store lets the adapter read lifecycle configuration, and an operator check where it does not.

**Privacy and access**

17. Private source bytes and manifests stay in private buckets. Public artifacts, logs, events and API responses carry opaque handles and digests only, under the boundary in [HTTP documents](HTTP_DOCUMENTS.md).
18. Sources of different sensitivity use separate buckets and separate credentials. A credential for project documents cannot read people data.
19. Three roles: writer (put, no delete), reader (get), and none for delete. No delete credential ships with this slice.
20. Endpoint, bucket names and credentials come from secret files. They never appear in argv, logs, errors or events. TLS is required outside loopback.

**Authority**

21. A stored snapshot is evidence of what was received. It is not an accepted domain entity, an approval or a release.
22. A hash proves byte identity, not trustworthiness, completeness or currency.

## Port (proposed)

| Operation | Returns | Notes |
| --- | --- | --- |
| `put_object(stream, expected_sha256, media_type)` | `ArchiveRef` | Rules 6 to 8. |
| `open_object(ref)` | verified byte stream | Rule 11. |
| `record_snapshot(source, ref, capture)` | `SnapshotRef` or no-op marker | Rules 2 to 5 and 9. |
| `snapshots(source)` | ordered manifests | Chain verified as read. |
| `record_derived(snapshot, producer, profiles, ref)` | `DerivedRef` | Refuses an unknown snapshot. |
| `capabilities()` | `StoreCapabilities` | Rules 13 to 16. |
| `rebuild_index(source)` | comparison report | Lists manifests, verifies the chain, compares with PostgreSQL. Reports differences; repairs nothing. |

There is no `delete`, `overwrite`, `move` or `set_head_from_bucket` operation.

## Acceptance tests

One contract suite runs against memory, filesystem and S3 adapters. All fixtures are synthetic.

- Same bytes twice store one object; recapture of unchanged head records no snapshot.
- Old bytes recaptured after a change record a new snapshot with a new sequence.
- A truncated or altered upload is caught at read-back and leaves no manifest.
- An expected-digest mismatch stops before any manifest.
- Different bytes offered under an existing digest key fail; the stored bytes are unchanged.
- A removed, reordered or edited manifest breaks chain verification with a fixed error.
- Two concurrent captures of different bytes yield two snapshots in a defined order, or one `VersionConflict` that succeeds on retry. Never one lost capture.
- A crash after put and before commit leaves the head unchanged; retry completes without duplicate objects.
- `rebuild_index` on an intact store matches PostgreSQL; on a damaged one it reports and changes nothing.
- A missing required capability stops start-up. A lifecycle expiry rule stops start-up where readable.
- Canary filenames, locators and tokens appear in no key, log line, event or error.
- A reader credential cannot put. A writer credential cannot delete or overwrite.
- Layering: nothing under `app.application.archive` imports a client library.

The S3 suite is gated on an explicit environment variable and a disposable bucket. A stand-in S3 server in CI proves the adapter against that server only.

## Limits and what is not claimed

- No specific store is supported until this suite has passed against it. "S3-compatible" varies: conditional put, checksum headers, versioning and object lock are each optional in practice.
- No retention periods, legal hold or regulatory immutability. No durations are invented here.
- No deletion, garbage collection or lifecycle management.
- No replication, backup or disaster recovery of the store, and no backup of PostgreSQL. Losing both loses the head; losing only PostgreSQL is recoverable to the last manifest.
- No client-side encryption. Server-side encryption is a store capability, not a guarantee made by this page.
- No objects above the single-request size the adapter is tested for; multipart upload is a later slice.
- No public route. Intake keeps its current local blob root until a separate change moves it behind this port.

## Open decisions

| Decision | Options | Owner |
| --- | --- | --- |
| Client library | optional extra for an existing S3 client, or a small signed-request client with no new dependency | coordinator |
| First store to qualify | whichever S3-compatible store the deployment already runs, or a self-hosted one | deployment owner |
| Sensitivity classes and their buckets | at minimum: project documents, people data, reference documents | private configuration owner |
| Retention classes | names only until policy and authority exist | not assigned |
| Moving HTTP intake behind the port | same release or later | coordinator |

## Build order

1. This page reviewed and the open decisions recorded.
2. Contracts with a description on every field; generated reference.
3. `ArchivePort` plus memory and filesystem adapters; contract suite; layering test.
4. Index migration and unit-of-work wiring; outbox event.
5. S3 adapter with capability probe; gated suite against a disposable bucket.
6. Qualification run against the chosen store, recorded separately from stand-ins.
