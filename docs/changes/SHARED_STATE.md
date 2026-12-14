---
title: Unreleased shared-state slice
version: 0.1.0
tags: [currentcraft, changelog]
status: candidate implementation, acceptance pending
---

# Unreleased: shared state with eight safeguards

Implemented `app.application.shared_state`: a pure-Python safeguards kernel (invariants, idempotency ledger, atomic transition, revision check, admission and bounded inbox, ownership map, snapshots and digests, work scope), eight Pydantic contracts, three ports, and `SharedStateService` with one fixed write path. Implemented `app.infrastructure.shared_state`: an in-memory store, backup and channel, a JSON file store with atomic replace and compare-and-swap under an advisory lock, and a backup on the existing `UnitOfWork.aggregates` port.

Added `scripts/gen_shared_state_docs.py`, the two new source prefixes in `scripts/check_release.py`, and the two packages in `pyproject.toml`. Existing behaviour, contracts, persisted identities and wire formats are unchanged. No existing module imports the new slice.

Validation on a reconstructed slice: 53 tests passed with no failures or skips, including the design-page example. The limited release scan reported no issues. Toolkit 0.1.1 staged-slice checks passed with zero layering and path findings and five analytic controls. Line coverage by stdlib trace was 100 percent for six modules and 95.8 percent for `json_file.py`, where the three unexecuted lines are the non-POSIX guards.

Not run locally: the full repository gate, coverage.py, Python 3.11, PostgreSQL, the DuckDB stand-in, NATS, Docker, HTTP and the private term scan. The sandbox has no internet access and no complete checkout, so hosted CI is separate evidence. The persistence stand-in used for the backup tests was a subset copied from `memory.py`.

Not done: the generated contract reference and JSON Schemas are not committed, so `ci_public.sh` has no drift gate for them yet. Run the generator, commit its outputs and add the `--check` line in one change. No coverage floors were added for the new modules. The root CHANGELOG is unchanged; this record is additive.

Not implemented or claimed: a participant adapter, an HTTP route, a composition root, a migration, authentication of participants, authority of any kind, safety on network or sync-client folders, preemptive cancellation, a package version bump, merge or deployment.

Design: [Shared state](../architecture/SHARED_STATE.md). Analysis: [Failure semantics](../architecture/FAILURE_SEMANTICS.md).
