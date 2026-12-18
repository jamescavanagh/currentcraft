---
title: Project link and reconciliation
version: 0.5.0
tags: [currentcraft, architecture, project-link, reconciliation, eventual-consistency]
status: proposed
---

# Project link and reconciliation

> [!warning] Status: proposed, docs only
> This page is a design source written before code. No contract, port, adapter, test, generated reference or migration exists for it. Every name below is a proposal. Nothing here was run.

## Purpose

A project usually lives in more than one system. A record system holds the project itself. A work tracker holds the tasks people act on. A document store holds the files. Each system changes on its own schedule, and no transaction spans them.

This slice gives a person one place to ask three questions and get an honest answer:

1. Which work items belong to this project, and which one is the primary one?
2. Which documents relate to this work item?
3. Where do the systems disagree, and how old is each side of the comparison?

It serves the purpose in the [docs index](../README.md): practical understanding and feasible choices. It reports. It does not decide, approve, repair or write back.

## Decisions recorded

Coordinator decisions of 2026-12-18.

| Decision | Effect on this page |
| --- | --- |
| Query responses carry opaque handles only. | No surface behind the query port returns a source identifier, location or name, and no resolve query is defined. |
| Binding confirmation uses a delegated list. | Rule 2 and the delegated list section. |
| Revocation is handled through confidence levels. | Rule 9 and the confidence levels section. Revocation lowers a level and removes nothing. |
| Statuses are compared as a completion fraction, shown as an angle on a 2D circle. | The completion reading section. Radius and height are not used. |
| Completion fractions may be proposed by an automated resource and are reviewed by the coordinator. | A proposed map is not used until its version is reviewed. |
| Two completion fractions agree when they are no more than 0.05 apart. | The tolerance in reconciliation, read as five percentage points. |
| Work item start and due dates are kept, with one day of slack. | Dates are part of the minimized observation. Two dates agree when no more than one calendar day apart. |

## Words

| Word | Meaning here |
| --- | --- |
| project link | The aggregate. One project, the external key that sources share, and the work items bound to it. |
| external key | An `ExternalReference(namespace, key)` from the [V1 slice](../domain/V1_DOMAIN.md). A source label, never an identity. |
| work item | One task-like record observed in a work tracker. It is a source occurrence, not the domain `Task` and not approved work. |
| member | A work item bound to a project link, with a role. |
| role | `primary` or `implementation`. Part of the binding, confirmed with it. |
| binding | The statement that a work item belongs to a project link. It is a candidate until a person confirms it. |
| delegated list | The versioned list of who may confirm or reject a binding, and in what scope. |
| delegate | One entry on that list: an opaque resource handle for a person, a scope and a validity window. |
| confidence level | A declared, ordered label on a binding, set by rule. Not a score and not a retrieval confidence. |
| observation | One versioned, minimized reading of one source record at one source time. |
| checkpoint | How far one source stream has been durably read. Each source has its own. |
| freshness | For one source: the time of the observation used and the checkpoint it came from. |
| completion map | Declared data that turns one source's status word into a completion fraction, or into no fraction with a reason. |
| completion fraction | A declared number from 0 to 1 for a status. A dictionary weight, not a measurement. |
| drift | A declared pair of fields that two sources report differently. |

## The aggregate

`ProjectLink` is the consistency boundary. Everything inside it changes in one atomic step; nothing outside it does.

| Part | Content |
| --- | --- |
| project | The opaque project UUID, the exact record version and the digest it was confirmed against. |
| external key | One `ExternalReference`. The namespace is deployment configuration. |
| members | Zero or more confirmed bindings, each with a work item handle, a role, a confidence level and its decision record. |
| candidates | Proposed bindings with the evidence that suggested them. They are not members. |
| history | Superseded and rejected bindings. Nothing is deleted. |

### Rules

1. **A key match is a candidate, never a binding.** Project identity is not parsed from a name, a field, a tag or a location. A matching key in a source field proposes a binding and nothing more.
2. **Confirmation is a human decision by a delegate.** A candidate becomes a member only with a recorded decision that carries the delegate, the delegated list version and hash, the evidence and the time. A decision from anyone not allowed by the delegated list is refused. Confirmation of a binding is not approval of the work, and it moves nothing on the [release ladder](../domain/RELEASE_LADDER.md).
3. **One project per link, one link per key.** Two links with the same `(namespace, key)` in one deployment scope fail closed. No code picks a winner.
4. **At most one primary.** A link has zero or one confirmed `primary` member. Zero is allowed and is reported as unknown with a reason. A second `primary` is refused until the first is superseded.
5. **A work item is a confirmed member of at most one link.** It may be a candidate for several.
6. **A member pins what was confirmed.** The binding records the project record version and digest. A later change to the project does not silently carry the binding forward as re-confirmed; the link reports it as confirmed against an earlier version.
7. **Rebinding is explicit.** Moving a work item to another link is a new decision that supersedes the old one. It is never automated.
8. **Malformed keys are held.** A key that does not satisfy the configured shape is kept as a candidate with a reason. It is neither corrected nor dropped.
9. **Revocation lowers confidence; it removes nothing.** When a delegate is revoked or leaves the list, the bindings that delegate confirmed stay members at a lower confidence level until a current delegate re-confirms or rejects them.

### Delegated list

- The list is declarative, versioned reference data. Infrastructure loads it and checks its hash; the application reads it through a port. Real lists stay outside this repository, which carries a synthetic one only.
- Each entry names one delegate by an opaque resource handle, the scope it may decide and a validity window.
- A decision is checked against the list in force at decision time. A delegate missing from the list, outside its scope or outside its window is refused before anything is stored.
- Being on the list is authority to confirm or reject bindings. It grants nothing else.
- A delegate is a person. An automated resource may propose a candidate and may never confirm one.

### Confidence levels

| Level | When |
| --- | --- |
| `confirmed` | A delegate on the current list, in scope and in window, confirmed it. |
| `confirmed_revoked` | It was confirmed, and that delegate has since been revoked or has left the list. |
| `candidate` | Proposed and not yet decided. |

- The level is derived by rule from the binding's decision and the delegated list in force. No model, score or retrieval result sets it.
- A new list version that drops or revokes a delegate lowers that delegate's bindings in one atomic step. History is kept.
- Re-confirmation by a current delegate is a new decision and restores `confirmed`.
- Every report and query response states the level. Reconciliation still runs on a `confirmed_revoked` binding and its findings carry the level.
- The level names and their number are a proposal.

### Binding states

```mermaid
stateDiagram-v2
  [*] --> candidate: "key match or operator proposal"
  candidate --> confirmed: "delegate decision, list version, evidence"
  candidate --> rejected: "delegate decision"
  confirmed --> confirmed_revoked: "delegate revoked or off the list"
  confirmed_revoked --> confirmed: "re-confirmed by a current delegate"
  confirmed_revoked --> rejected: "delegate decision"
  confirmed --> superseded: "explicit rebinding or removal"
  rejected --> candidate: "new evidence"
```

## Observations and eventual consistency

Each source is read on its own stream. The slice assumes at-least-once delivery, out-of-order arrival and long gaps.

1. **No transaction spans sources.** Each source has its own stream, checkpoint and observation versions.
2. **A checkpoint advances only after the whole run is durably stored.** A failed page, a failed store or a changed profile holds it.
3. **Replays are harmless.** The same source identity with the same content digest stores no new version.
4. **Older never replaces newer.** An observation older than the stored one, or a different projection at the same source time, fails closed.
5. **Absence is not deletion.** A record missing from a scan proves nothing. Deletion needs its own verified signal and policy.
6. **Every answer states its freshness.** A reading names, per source, the observation time and the checkpoint. The reader decides whether that is fresh enough.
7. **Convergence is not timed.** If the sources stop changing and reads keep succeeding, the drift report stops changing. No bound on how long that takes is claimed.

A minimized work item observation keeps its completion reading and its start and due dates. It keeps no name, body, status word or free text.

Writes reuse the eight protections in [Shared state](SHARED_STATE.md): one key per intent, a revision the decision was based on, one owner per section, one compare-and-swap. Why each matters is in [Failure semantics](FAILURE_SEMANTICS.md).

```mermaid
flowchart LR
  REC["Project record source<br/>poll, own checkpoint"] --> OBS["Versioned observations"]
  WRK["Work tracker source<br/>poll, own checkpoint"] --> OBS
  DOC["Document source<br/>poll, own checkpoint"] --> OBS
  OBS --> CAND["Candidate bindings<br/>key match, never identity"]
  DEL["Delegated list<br/>versioned, hash-pinned"] --> DEC["Delegate decision"]
  CAND --> DEC
  DEC -->|"confirmed, with evidence"| LINK["ProjectLink<br/>members with confidence level"]
  DEL -->|"revocation lowers level"| LINK
  LINK --> RECON["Reconciliation<br/>field owners, freshness"]
  OBS --> RECON
  RECON --> DRIFT["Drift report<br/>read-only"]
  LINK --> Q["Graph query port<br/>read-only, opaque handles"]
```

## Completion reading

Status words differ between sources and between scopes inside one source. They are compared through one number.

### Completion map

- A completion map has one entry per source, status scope and status word. The entry gives either a completion fraction $c$ with $0 \le c \le 1$, or no fraction with a reason. Fractions are exact decimals, not floats.
- **Progress statuses get a fraction.** Within one scope, the fractions follow the scope's own order of progress and never decrease along it.
- **Other statuses get no fraction.** A status that says work is held, blocked, at risk or cancelled says nothing about how complete it is. Its entry carries a reason and a flag instead of a number. An earlier fraction is not carried forward as the current one.
- **Unknown is not zero.** A status missing from the map yields no fraction with the reason `unmapped`. It is never read as $c = 0$.
- **The fraction is declared, not measured.** It is a dictionary weight. $c = 1$ means the source uses its final progress status. It is not approval, acceptance or release.
- The map is declarative, versioned and hash-pinned. Only the fraction, the flag and the reason are kept from a status; the status word is not. Real maps stay outside this repository.

### Proposal and review

- An automated resource may propose a map version. It works from each scope's ordered statuses and their kinds, and records what it used.
- A proposed version is a candidate. It is not loaded for reconciliation or for any query.
- The coordinator reviews it. A reviewed version records the reviewer, the time and the hash that was reviewed. Any later edit is a new version that needs its own review.
- Review accepts the weights as a working convention. It does not validate them as a measure of progress.

### The circle

The fraction is shown as an angle on a circle of fixed radius:

$$\theta = 2\pi c$$

- The reading is the **arc** from $0$ to $\theta$, not a point at $\theta$. An empty arc and a full circle are different pictures, so $c = 0$ and $c = 1$ are never confused. Code must not reduce $\theta$ modulo $2\pi$.
- No fraction means no arc. It is drawn as an unfilled ring with its flag.
- The angle is a display of a declared fraction. It is not a probability, not a physical quantity and not a measure of readiness.
- The representation is two-dimensional. Radius and height carry nothing here. Using radius for effort and height for a monetary amount is intended later work with its own page; neither is defined or built.

### In reconciliation

Two fractions for a declared pair `agree` when $|c_1 - c_2| \le 0.05$, and `differ` otherwise. The bound is inclusive and is five percentage points, not five percent of either value. A side with no fraction gives `one_side_unknown` and keeps its reason and flag. The report names both map versions and hashes.

## Reconciliation

Reconciliation compares; it never repairs.

- **One owner per field.** A declared ownership map names the single source that owns each field. The other side is a copy. Ownership says whose value is the reference. It is not authority to change the other system.
- **Only declared pairs are compared.** A comparison map lists which field on one source corresponds to which on another, and how values are mapped. An undeclared pair is `not_comparable`. Statuses are compared only as completion fractions. All maps are declarative, versioned data loaded by infrastructure; real ones stay outside this repository.
- **Dates have one day of slack.** Two dates for a declared pair `agree` when they are no more than one calendar day apart, inclusive. They are compared as calendar dates in one configured time zone, never as instants.
- **Findings, not fixes.** Each compared pair yields one finding:

| Finding | Meaning |
| --- | --- |
| `agree` | Both sides known and equal under the declared mapping and tolerance. |
| `differ` | Both sides known and unequal. The owner's value is named as the reference. |
| `one_side_unknown` | One side has no value. The reason is kept. |
| `not_comparable` | No declared mapping, or a value outside the mapping. |
| `stale` | Either side is older than the declared bound, so no agreement or difference is asserted. |

- **The report carries its envelope.** Source and version of each side, mapping hash, ownership map hash, freshness per source, the confidence level of the binding, and the run that produced it.
- **No writeback.** A later slice may deliver one owner-side field at a time through an explicit intent, a claim before the attempt, an independent readback and operator reconciliation after any uncertain outcome. That slice needs its own page.

## Documents

A document relates to a work item through a candidate edge only.

- The edge runs from an exact document revision and locator (page, section or cell, as in [Hierarchical evidence chunks](EVIDENCE_CHUNKS.md)) to a work item handle.
- It records what suggested it: a shared key, a path convention applied by a private adapter, a retrieval hit, or an operator.
- Retrieval confidence is not relation confidence. A score never confirms an edge.
- Confirmation follows the same delegate decision rule as a binding, and the same confidence levels. A confirmed edge still asserts nothing about document approval or lifecycle.

## Query port

`ProjectGraphQuery` is read-only and array-free. It is the single port an HTTP route, a tool-protocol server or a dashboard would sit behind. This repository ships none of those.

| Query | Returns |
| --- | --- |
| project by external key | The link handle, the binding counts by confidence level and role, and freshness per source. An unknown key returns not found, with no hint of near matches. |
| work items for project | Member handles with role, confidence level and completion reading, bounded, with an opaque cursor. |
| documents for work item | Edge handles with confidence level and evidence kind, bounded, with an opaque cursor. |

Every response uses opaque handles only: no source identifier, location, name or free text, on any surface. There is no query that turns a handle back into a source location. A reader who needs to open a record goes to the source system with their own access there.

Every response states the confidence level of what it returns, the freshness of each source, and that it is an observation, not an approval.

## Proposed slice

| Layer | Proposal |
| --- | --- |
| `app.application.project_link` contracts | `ProjectLink`, `LinkMember`, `MemberBinding`, `BindingDecision`, `ConfidenceLevel`, `DelegatedList`, `Delegate`, `SourceObservation`, `Freshness`, `CompletionMap`, `CompletionMapReview`, `CompletionReading`, `FieldOwnership`, `ComparisonMap`, `DriftFinding`, `DriftReport`, `DocumentLinkCandidate` |
| ports | `ProjectRecordSource`, `WorkItemSource`, `DelegatedListSource`, `CompletionMapSource`, `BindingRegistry`, `ProjectGraphQuery` |
| `app.infrastructure.project_link` | In-memory adapters, hash-checked loaders for the delegated list and the completion map, and a synthetic fixture only. Source adapters for real systems are private. |

Contracts are Pydantic with a description on every field. Persisted identities of existing records do not change.

## Acceptance tests

All on synthetic fixtures.

- A key match alone creates a candidate and never a member.
- Confirmation without a decision record, a delegated list version or evidence is refused.
- A decision from a handle that is absent from the delegated list, outside its scope or outside its window is refused and stores nothing.
- A delegated list whose hash does not match is refused at load.
- An automated resource cannot confirm or reject.
- Revoking a delegate lowers that delegate's bindings to `confirmed_revoked` in one step, unbinds none and keeps history. Bindings confirmed by other delegates are unchanged.
- Re-confirmation by a current delegate restores `confirmed` as a new decision.
- A second `primary`, a duplicate `(namespace, key)`, and a second confirmed link for one work item are each refused.
- A malformed key is held as a candidate with a reason.
- A replayed observation stores no new version; an older observation and a same-time projection drift fail closed.
- A held checkpoint does not advance on a failed page or a failed store.
- A record absent from a scan produces no deletion and no finding of removal.
- A completion map with a fraction outside 0 to 1, a decreasing fraction along a scope's progress order, or a mismatched hash is refused at load.
- A proposed completion map version without a review record is refused for reconciliation and for queries. An edit after review needs a new review.
- An unmapped status and a held or cancelled status each yield no fraction with a reason, never zero.
- The arc for $c = 0$ and the arc for $c = 1$ are distinct readings; no angle is reduced modulo a full turn.
- Two fractions exactly 0.05 apart `agree`; any larger gap `differ`; a side with no fraction is `one_side_unknown`.
- Two dates one calendar day apart `agree`; two days apart `differ`; the result does not change with the time of day of either observation.
- Each finding kind is produced by a fixture built for it, and `stale` wins over `differ` when either side is past its bound.
- An undeclared field pair is `not_comparable` and is never compared.
- A document edge stays a candidate regardless of its retrieval score.
- Query responses contain no source identifier, location, name, status word or free text, and always carry confidence level and freshness.
- Layering: the application slice imports no infrastructure, driver or numeric library.

## Not claimed

- No code, contract, generated reference, migration or route.
- No source adapter, schedule, tool-protocol server or dashboard.
- No writeback, repair, deletion or automatic binding.
- No bound on convergence time and no exactly-once claim.
- No identity check: the delegated list says which handle may decide; proving a caller is that person is a deployment concern.
- No measured progress: a completion fraction is a declared weight for a status word, proposed by an automated resource and reviewed as a convention.
- No statistical meaning in a confidence level: it is a rule-derived label.
- No radius or height reading: effort and monetary amount are not modelled here.
- No process validity: a link, a role, a level, a fraction or an agreement between sources is not evidence that work is ready, approved or complete.

## Open decisions

| Decision | Why it blocks |
| --- | --- |
| Scope in which an external key is unique | Rule 3 needs it. |
| Whether one work item may ever serve two projects | Rule 5 forbids it today. |
| What to report when a source shows two plausible primaries | Rule 4 refuses the second; the reader still needs an explanation. |
| The names and number of confidence levels | Rule 9 uses three proposed levels. |
| Freshness bounds per source | `stale` needs them. |
| Deletion signal and policy | Absence is not deletion; nothing else is defined. |
