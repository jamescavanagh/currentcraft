---
title: Unreleased workspace plan (MVP) slice
version: 0.1.0
tags: [currentcraft, changelog, workspace-plan, mvp]
status: candidate implementation, acceptance pending
---

# Unreleased: workspace plan (MVP)

Implemented `app.application.workspace_plan` and `app.infrastructure.workspace_plan` for the design in [Workspace plan (MVP)](../architecture/WORKSPACE_PLAN.md): the public half of the eight MVP steps, from a sanitized ERP snapshot to a reviewable, region-scoped migration plan and a guarded executor.

- **Contracts.** 37 Pydantic contracts with a description on every field: snapshot (projects, lines, time cards, users), org chart, workspace inventory, access and sizing policies, destination layout, readings, registry, dashboard, plan, authority, status, receipts and the dry-run report.
- **Ports.** `ErpSource`, `OrgChartSource`, `WorkspaceObserver`, `WorkspaceDestination` (status before apply) and `RegistryStore`.
- **Rules.** `match_users` (opaque key equality only), `discover_homes` (exact external key only, dedicated containers first, conflicts held), `propose_access` (default deny, highest level wins, rule ids kept), `size_project` (inclusive thresholds, basis and currency never mixed, third-party share), `render_sizing_doc`, `build_registry`, `dashboard`.
- **Planner.** `plan_migration` emits content-addressed commands (UUIDv5 of the fingerprint) for one region: create, promote or relocate the project container, attach the sizing document, set access, tag, and create manager-visible personal spaces for full members. A partial snapshot or unmapped region plans nothing.
- **Executor.** `execute_plan` requires an `ExecutionAuthority` for the exact plan digest and region, consults the idempotency ledger, asks the destination for status before every write, and stops on `unknown`, rejection, key reuse or an unapplied dependency. Re-running with the returned ledger, or with a lost ledger against the same destination, writes nothing twice.
- **Adapters.** JSON bundle loader for the three sources, an atomic JSON registry store and an in-memory destination with reject, unknown-status and transport-failure switches.
- **Dry run.** `scripts/workspace_plan_dry_run.py` prints the plan summary for a bundle and writes nothing. Synthetic fixture: `tests/fixtures/workspace_plan/synthetic.json`.

Registered the packages in `pyproject.toml` and the source prefixes in `scripts/check_release.py`. Existing behaviour, contracts, persisted identities and wire formats are unchanged; no existing module imports the new slice. New persisted identity: command ids under `COMMAND_NAMESPACE`, pinned by a test.

Choices made in code for review:

- Sizing thresholds, access rules, role handles, regions and layout are all supplied configuration; the fixture values are synthetic and are not a proposal for production.
- `major_project` needs all three: project qualification, total at or above `major_amount`, and third-party share at or above `major_third_party_share`.
- A home larger than the tier calls for is kept (finding `home_larger_than_tier`); nothing is demoted.
- A region rule applies to org chart members of the project's region, so every full member in a region sees its projects at the rule's level. Set that rule to `none` or remove it for stakeholder-only visibility.
- Personal spaces are planned only for `full_member` entries with a manager; the manager is the only extra viewer. Workspace owners and administrators still see them (finding `admins_retain_visibility`).

Validation on a reconstructed slice: 39 tests passed with no failures or skips on Python 3.12 and Pydantic 2.13.4. `_Frozen`, `ExternalReference`, `canonical_digest` and `IdempotencyLedger` were copies of the repository code. `pyproject.toml` and `scripts/check_release.py` were rebuilt byte-for-byte (Git blob hashes matched `main`) before editing. The release check on the reconstructed tree reported no issues; a scan of the new files for enterprise vocabulary found none.

Not run: the full repository gate, coverage, Python 3.11, `dmgov accept`, the private term scan, PostgreSQL, NATS, Docker and HTTP. The sandbox has no internet access and no full checkout, so hosted CI is separate evidence.

Not done:

- The private ERP source adapter and sanitizer (projects, lines, time cards, and the users table that also serves as the org chart source) and the live workspace observer and destination adapters. They implement the ports in the private repository.
- No composition root, HTTP route or generated contract reference; the slice is not yet in `scripts/gen_agency_contract_docs.py`. No coverage floor was added. The docs index row and root CHANGELOG are unchanged; this record is additive.
- The private sanitizer's email normalization and keyed hashing for the match key.

Coordinator decisions (2026-12-24):

- Org chart matching: the ERP users table carries the org chart link; users merge on work email address. The private sanitizer turns the email into the opaque match key; the address never enters the public tree.
- Sizing thresholds are set by service managers and supplied as a versioned `SizingPolicy`.
- Region rules stay provisional and will be refined later.
- The command id scheme and `COMMAND_NAMESPACE` are accepted.
- Every full member has a company email by employee class rule. Duplicate ERP accounts of one person resolve to the single sign-on account as primary; native logins are secondary. Implemented as `ErpUser.account_role` (default `primary`, so existing payloads load unchanged), `primary_accounts`, `UserMatch.primary_user`, and hours folded into the primary in sizing.

Not implemented or claimed: any live read or write, permission change, production policy, measured domain project size, deletion, demotion, time-entry move, exactly-once external write, merge or deployment.
