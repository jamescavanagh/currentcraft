---
title: Workspace plan (MVP): ERP projects to workspace structure, access and migration
version: 0.1.0
tags: [currentcraft, architecture, workspace-plan, mvp]
status: implementation candidate; synthetic tests only; no live source or destination adapter
---

# Workspace plan (MVP)

> [!warning] Status: implementation candidate
> Contracts, ports, pure rules, a planner, a guarded executor, JSON fixture sources and an in-memory destination are implemented in `app.application.workspace_plan` and `app.infrastructure.workspace_plan`, with synthetic tests only. The private ERP source adapter, the org chart workbook reader and the live workspace destination adapter are **not** in this repository. Every threshold, rule table and layout here is supplied configuration; no production policy is defined or implied.

## Purpose

Use project records from the ERP to decide where each project lives in the work-management workspace, who can see it, and how big it is, so the workspace carries less clutter and every project has one findable home. The slice turns read-only inputs into a reviewable, deterministic plan. Applying the plan is a separate, explicitly authorized step.

```mermaid
flowchart LR
  ERP["ErpSource (private adapter)<br/>projects, lines, time cards, users"] --> M["match_users"]
  ORG["OrgChartSource (private reader)"] --> M
  INV["WorkspaceObserver (private adapter)<br/>spaces and containers"] --> D["discover_homes"]
  ERP --> D
  M --> A["propose_access<br/>AccessPolicy"]
  ERP --> S["size_project<br/>SizingPolicy"]
  S --> DOC["render_sizing_doc"]
  D --> R["build_registry"] --> DB["dashboard"]
  S --> R
  A --> P["plan_migration<br/>DestinationLayout, one region"]
  D --> P
  S --> P
  ORG --> P
  P -->|"dry-run report"| HUM["Coordinator review"]
  HUM -->|"ExecutionAuthority (plan digest)"| X["execute_plan<br/>ledger + reconcile before retry"]
  X --> DEST["WorkspaceDestination (private adapter)"]
```

## Requirements mapped to rules

| Step | Requirement | Rule |
| --- | --- | --- |
| 1 | Pull projects, project lines, time cards and user info from the ERP | R1 |
| 2 | Reference ERP users against the org chart | R2 |
| 3 | Reference existing workspace projects for project ids | R3 |
| 4 | Region and stakeholder decide an access level, to remove clutter | R4 |
| 5 | A project starts as one opportunity task in the master calendar, grows to a list, and a large project with heavy third-party involvement gets a folder | R5, R7 |
| 6 | Collate lines and time cards into a document attached to the project; size follows from it | R5, R6 |
| 7 | Tag every project and container in a central registry shown as a dashboard | R8 |
| 8 | Migrate existing projects into the new layout, and give every full member a personal space visible to their manager | R7, R9 |

## Entities

- **ErpSnapshot**: one sanitized extraction with source profile and version, capture time, completeness, projects, lines, time cards and users. The private adapter and sanitizer produce it; raw payloads never reach it.
- **OrgChart**: a versioned list of people with an opaque match key, manager, region and membership class.
- **WorkspaceInventory**: observed spaces (regional, personal, calendar, other) and containers (task, list, folder) with the external key each carries, if any.
- **AccessPolicy**, **SizingPolicy**, **DestinationLayout**: versioned, supplied configuration.
- **UserMatch**, **HomeDiscovery**, **AccessProposal**, **SizingReading**: rule outputs. Each is a reading or a proposal, never an applied change or an approval.
- **Registry** and **Dashboard**: the central repository of project tags and its summary.
- **MigrationPlan**: ordered, content-addressed commands for one region, plus findings that need a person.
- **ExecutionAuthority**: a recorded human decision that names the exact plan digest and region it releases.

## Rules

**R1. Snapshot.** Ids are unique per kind. Every line and time card names a project in the snapshot; every time card and stakeholder names a user in it. Amounts and hours are exact decimals, never floats. Hours per entry are above 0 and at most 24. Line categories keep internal labor, outsourced labor, vendor services, equipment, materials, travel and other apart, and every line states its amount basis (sell, cost or budget). A `partial` snapshot can be read and sized provisionally but never planned for migration: a missing row is not a deletion.

**R2. User matching.** A user matches a person only when both carry the same opaque match key and exactly one person has it. Coordinator decision (2026-12-24): the ERP users table carries the org chart link, and users merge with org chart people on work email address. The private sanitizer derives the match key from the email (its normalization and keyed hashing are private rules); public contracts, fixtures, reports and logs never carry the address. Public code compares keys and never names, addresses or titles. Every full member has a company email (an employee class rule), so `no_key` is not expected for them. One person can hold several ERP accounts (coordinator decision, 2026-12-24): the single sign-on account is `primary` and a native login is `secondary`; they share the match key. A secondary account matches the same person as its primary, and its time card hours fold into the primary in sizing (R5, R6). A lone account is its own primary. Two primaries on one key, or several secondaries with no primary, are `ambiguous`. The private adapter emits one org chart entry per person, never one per account. Outcomes: `matched`, `unmatched`, `ambiguous` (two or more people share the key), `no_key`. Only a matched user can receive access.

**R3. Home discovery.** A project's home is found only by exact equality of its external key (namespace and key) with the key a container carries. Names, titles and fuzzy matches are never used. Among matching containers, dedicated lists and folders take precedence over tasks. Exactly one dedicated list or folder, or else exactly one task, is `found`. Two or more qualifying lists or folders (a list and a folder included), or two or more tasks with no dedicated container, is `conflict` and is held for a person; no winner is picked. Nothing matching is `not_found`. A discovery is evidence for a project link candidate; confirming a binding still goes through `app.application.project_link`.

**R4. Access.** Default is no access. A stakeholder role rule grants its level to the matched person holding that role on the project. A region rule grants its level to every matched org chart member whose region equals the project's region and whose membership class is listed. When several rules apply, the highest level wins (`none < view < comment < edit < full`) and every applying rule id is recorded. A proposal at `none` is not emitted. A proposal is not a permission change and not an approval. Region rules are provisional (coordinator decision, 2026-12-24): they will be refined later, and stakeholder role rules are the primary control until then.

> [!note] Workspace owners and admins
> A destination's owners and administrators can usually see every space, private or not. A proposal of `none` does not hide a project from them, and the plan says so in its findings.

**R5. Sizing.** Only lines whose basis and currency equal the policy's are summed; any other line makes the reading `not_comparable` with no tier. Third-party amount is outsourced labor plus vendor services. Hours are summed from time cards. A project with no lines and no hours has no tier (`no_evidence`). Otherwise:

- `project` when total amount ≥ `project_amount` or hours ≥ `project_hours`;
- `major_project` when it qualifies as `project`, total amount ≥ `major_amount`, and third-party share ≥ `major_third_party_share`;
- otherwise `opportunity`.

Thresholds are set by service managers (coordinator decision, 2026-12-24) and supplied as a versioned `SizingPolicy`; the repository holds no production value. Boundaries are inclusive. Shares are exact decimals in [0, 1]. A reading from a partial snapshot is marked `provisional`. A tier is a reading under a versioned policy, never an approval or a commercial value, and it is not written to the domain `Project.project_size`.

**R6. Sizing document.** The document lists totals per category, hours per resource handle, the tier, the policy id and version, the snapshot digest, and a line saying the tier is a proposed reading. It never contains the external key, names, addresses or line descriptions. Its digest goes into the plan, so a changed document is a changed command.

**R7. Structure.** The target container kind follows the tier: `opportunity` → task in the layout's master calendar list, `project` → list in the region's space, `major_project` → folder in the region's space. For each project in the planned region:

| Discovery | Current home | Command |
| --- | --- | --- |
| `not_found` | none | `create_container` of the target kind |
| `found` | target kind, in the region's space (or the calendar for an opportunity) | none |
| `found` | target kind, elsewhere (for example a personal space) | `relocate_container` |
| `found` | smaller kind than the target | `promote_container`: create the larger container and link the old home; the old item is kept, not moved or deleted |
| `found` | larger kind than the target | none; a finding `home_larger_than_tier` (no automatic demotion) |
| `conflict` | any | none; finding `home_conflict` |
| any | tier unknown | none; finding with the sizing reason |

Then, once a container exists or is planned: `attach_sizing_doc`, one `set_access` per proposal, and `tag_container` with the region and tier tags. A project with no region gets finding `no_region`. A region with no space in the layout gets `no_region_space` and no commands.

> [!note] Relocation is recreate-and-move
> Work-management APIs commonly cannot move a whole list or folder between spaces. `relocate_container` is one intent; the destination adapter decides how to realize it (for example create in the new space and move tasks) and must report it as one verified receipt.

**R8. Registry and dashboard.** One registry entry per snapshot project: project id, region, tier, discovery outcome, current home kind and handle, planned target kind, tags, and the policy versions and snapshot digest it was computed from. The registry digest is canonical. The dashboard counts entries by region and tier, by discovery outcome, and counts unmatched or ambiguous users. Amounts are not on the dashboard.

**R9. Personal spaces.** For every org chart member with membership `full_member` in the planned region and no observed personal space owned by them, plan `create_personal_space` with the member as owner and their manager as the only additional viewer. A member without a manager gets finding `no_manager` and no command. The admin caveat in R4 applies.

**R10. Command identity.** A command's fingerprint is the canonical digest of its kind, target, parameters and dependencies. Its id is a UUIDv5 of the fingerprint in a fixed namespace, so the same inputs always produce the same ids and plan digest, and a retry of a plan is recognizable. The scheme and `COMMAND_NAMESPACE` were accepted by the coordinator on 2026-12-24; changing either changes every persisted command id. Commands that depend on a container to be created reference it as `plan:<command id hex>` and list it in `depends_on`.

**R11. Execution.** `execute_plan` runs only with an `ExecutionAuthority` whose plan digest and region equal the plan's, with at least one evidence id, decided no later than the execution time. For each command, in order:

1. The idempotency ledger is consulted. A replay is skipped with its first receipt. A key reused with a different fingerprint stops execution.
2. A command whose dependency has not been applied stops execution.
3. Before any write, the destination is asked for the command's status. `applied` is recorded as `already_applied` and nothing is written. `unknown` stops execution (`reconcile_unavailable`): an uncertain external write is never retried blindly.
4. Only on `absent` is the command applied. `applied` is recorded in the ledger. `rejected` or `unknown` stops execution with the safe reason code.

A stop leaves every earlier receipt and ledger entry in place; re-running the same plan with the returned ledger continues from where it stopped and creates nothing twice. Execution is not an approval of the projects, the sizes or the access levels; it applies the commands the authority released.

## Acceptance cases

| Case | Expected |
| --- | --- |
| Line or time card names an unknown project; float amount; 25 hours | Snapshot refused |
| Same match key on two people | `ambiguous`, no access |
| Native and single sign-on accounts of one person | Both `matched` to the person; hours under the primary |
| Two primary accounts on one key | `ambiguous`, no access |
| Same project title, different external key | `not_found` |
| A list and a folder both carry the key | `conflict`, no commands |
| Stakeholder `edit` and region `view` for one person | One proposal at `edit` with both rule ids |
| Total exactly at `project_amount` | `project` |
| Large total, third-party share below threshold | `project`, not `major_project` |
| A line in another basis or currency | `not_comparable`, no tier, no commands |
| Partial snapshot | Provisional readings; no migration commands; finding `partial_snapshot` |
| Opportunity task in a personal space, tier `project` | `promote_container` to a list in the region's space |
| Same inputs twice | Identical command ids and plan digest |
| Authority for another digest or region | Refused, nothing applied |
| Run, then run again with the returned ledger | Second run applies nothing new |
| Destination status `unknown` | Stop before applying; later commands untouched |
| Report and document text | No external keys, names, addresses or emails |

## Dry run

`python3 scripts/workspace_plan_dry_run.py tests/fixtures/workspace_plan/synthetic.json --region region.north` prints the registry, dashboard, findings and plan for the synthetic fixture as JSON. It reads files only and writes nothing.

## Not claimed

No ERP, org chart or workspace adapter; no live permission change; no production thresholds, rule tables, layout or region list; no measured project size in the domain; no deletion, demotion or move of time entries; no exactly-once external write; no protection from workspace owners and administrators; no HTTP route; no generated contract reference yet.
