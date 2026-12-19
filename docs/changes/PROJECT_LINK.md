---
title: Unreleased project link slice
version: 0.1.0
tags: [currentcraft, changelog]
status: candidate implementation, acceptance pending
---

# Unreleased: project link contracts and rules

Implemented `app.application.project_link`: sixteen Pydantic contracts and a module of pure rules for the design in [Project link and reconciliation](../architecture/PROJECT_LINK.md).

- **Bindings.** `propose` adds a candidate and never a member. `decide` applies one delegate decision, checked against the delegated list version, digest, scope and window in force at decision time. `apply_delegated_list` lowers a confirmed binding to `confirmed_revoked` when its delegate is no longer allowed, and removes nothing. `registry_violations` reports a duplicate external key and a work item that is a member of two links.
- **Completion.** `read_completion` turns a status word into a fraction or into none with a reason, drops the word, and refuses a map version without a matching review. `arc_turns` gives the arc of the 2D circle without wrapping.
- **Reconciliation.** `accept_observation` treats equal content as a replay and refuses an older observation and same-time drift. `reconcile` compares only declared pairs, with five percentage points of tolerance for fractions and one calendar day for dates, and `stale` wins over every other finding.

Added the source prefix in `scripts/check_release.py` and the package in `pyproject.toml`. Existing behaviour, contracts, persisted identities and wire formats are unchanged. No existing module imports the new slice.

Choices made in code that the design page does not spell out, for review:

- A binding whose key is malformed cannot be confirmed. It stays a candidate until the source is corrected and observed again.
- A confirmed member is removed by a `superseded` decision. A `rejected` decision on it is refused.
- Earlier decisions are kept on the binding in `prior_decisions`.
- A decision whose id is already in force on the binding is answered as a replay.
- When both sides lack a fraction the finding is `one_side_unknown`.

Validation on a reconstructed slice: 25 tests passed with no failures or skips on Python 3.12.16 and Pydantic 2.13.4. Three imported modules were stand-ins copied from the repository: `_Frozen`, `canonical_digest` and `ExternalReference`. The pushed slice and test files have the same Git blob hashes as the files that were tested. The limited release scan on the new files reported no issues.

Not run locally: the full repository gate, coverage, Python 3.11, the governing toolkit checks, the private term scan, PostgreSQL, NATS, Docker and HTTP. The sandbox has no internet access and no complete checkout, so hosted CI is separate evidence.

Not done:

- The design page callout and the docs index row still say docs only. Update both with this change before merge.
- No ports, no adapters, no composition root and no generated contract reference. No coverage floors were added.
- From the design page's acceptance list, three items have no code yet: the checkpoint that is held on a failed page or store, the document edge, and the query port responses.
- The root CHANGELOG is unchanged; this record is additive.

Not implemented or claimed: any source adapter, schedule, tool-protocol server, writeback, repair, deletion, authentication of a delegate, measured progress, a package version bump, merge or deployment.
