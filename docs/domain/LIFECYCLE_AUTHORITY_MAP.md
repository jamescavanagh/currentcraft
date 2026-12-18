---
title: Lifecycle stage authority map and review checklist
version: 0.11.0-design.1
status: proposed; docs only; not implemented
tags: [currentcraft, domain, lifecycle, authority, decision-record]
---

# Lifecycle stage authority map and review checklist

> [!note] Status
> Proposed design, docs only. Implemented: this page. Not implemented: contracts, validators, ports,
> persistence, evaluators or UI. Not claimed: actual delegations, authority verification, operating policy,
> process validity or completion of any release exit criterion. No schemas, generated references or runtime
> behavior change in this slice.

> [!warning] Naming
> Lifecycle stages **L1 to L6** describe how delivered work moves through a project. They are unrelated to the
> build phases P0 to P7 in [PHASE_TRACEABILITY.json](PHASE_TRACEABILITY.json).

## Purpose

Track one subsystem, its components and their associated records across the delivery lifecycle, and make
visible which decisions need a person with recorded authority. Operands are objects (things); people are
resources that execute processes and exercise authority, never objects acted upon.

Principle 7 of [Docs-first design](../DOCS_FIRST.md) applies throughout: a record, a gate entry or a model
score never releases work. This page names, stage by stage, which decisions that principle covers.

## Stages

| Stage | What happens | Primary records |
| --- | --- | --- |
| L1 Intake and estimate | Requirement enters through the estimate worksheet; equipment lines are cross-referenced to an item catalog; a priced proposal is produced | Estimate revision and line, catalog cross-reference, proposal revision and line |
| L2 Construction drawing | The subsystem or component is drawn and issued for a stated purpose | Drawing, drawing revision, release record ([controlled release](DRAWING_CONTROLLED_RELEASE.md)) |
| L3 Physical component | The component is ordered, received and staged | Purchase order line, receipt, serial or asset tag, custody evidence |
| L4 Install, commission and integrate | The physical unit is installed at a location, configured and integrated | Installation record, deployed configuration, commissioning evidence, redline or approved deviation |
| L5 Test and accept | The installed configuration is tested against an approved basis | Test basis, results, exceptions, acceptance decision |
| L6 Sign-off | Defined scope is signed off and closed out | Sign-off decision, retained as-built and configuration set, open exceptions with owners |

## Identity persists; records accumulate

An estimate line does not *become* a drawing, and a drawing does not *become* a device. The subsystem and its
components keep stable identities across stages. Each stage adds records that bind to those identities and to
the **exact** upstream revision or configuration they relied on (W3C PROV-O `wasDerivedFrom`, `used`,
`wasAttributedTo`). A link says where to look; it does not prove which revision governed the work
(ISO 15489-1 records as evidence; ISO 23081 identity and context metadata).

Relationships are many-to-many: one drawing can cover several components, and one component can depend on
several drawings. A field or status on a work-tracker item may *display* a release; it is never the release
record.

## Evidence, decision, authorization

Every stage view separates three things:

1. **Evidence:** what happened (a receipt, a scan, a test result, a file).
2. **Decision:** a person with recorded authority chose release, hold, return or reject for an exact scope.
3. **What it authorizes:** the specific next action the decision permits, and nothing else.

```mermaid
flowchart LR
  E["Evidence<br/>captured facts"] --> R["Review<br/>reading computed, blockers listed"]
  R --> D["Decision<br/>person, authority, exact pin"]
  D -->|"release"| A["Authorizes one next action"]
  D -->|"hold / return / reject"| B["Recorded with reason"]
  E -.->|"never directly"| A
```

## Authority map

Role labels are **proposed placeholders**. Actual delegations are deployment policy, held outside the public
tree. No person or delegation is assigned by this page.

| Stage | Decisions needing human authority | Proposed decision role |
| --- | --- | --- |
| L1 | Approve the exact estimate revision and scope basis used for pricing. Authorize the exact proposal revision for issue and any later scope or price change. Record customer acceptance, purchase order or contract, and internal baseline acceptance as **separate** decisions. A catalog match is evidence, not substitution approval. | Estimating approver; commercial approver; customer representative; internal baseline owner |
| L2 | Authorize an exact drawing revision for a stated issue purpose. Decide whether a newer revision supersedes the current release and which downstream records need impact review. | Engineering release authority (author, reviewer and distributor are not this role by default) |
| L3 | Commit spend against an approved basis. Approve substitutions, shortages and exceptions before they are relied on. Release staging or dispatch where required. | Purchasing approver; engineering for technical suitability; commercial or project authority for scope and cost impact; operations dispatch authority |
| L4 | Release the work package to the field once prerequisites and resources are met. Approve field deviations and any controlled energization or cutover. Recording an installation is evidence, not permission. | Work-package release authority; engineering for deviations; site or system authority for energization and cutover |
| L5 | Approve the test basis and changes to it. Decide accept, hold or return for the **tested configuration**. Exceptions and retest obligations stay explicit; accepting an exception never turns a failure into a pass. | Technical authority for the basis; acceptance authority for the result, including the customer where required |
| L6 | Sign off the defined scope and the exact closeout set, with retained exceptions and their owners. Customer sign-off and internal closeout are separate decisions. | Contract-designated customer signatory; internal closeout authority |

Three decisions must never inherit each other's approval: **issuing a drawing, committing spend and releasing
field work**. One resource may hold more than one authority; each decision is still recorded separately.

## What never counts as a decision

Task status or completion, folder location, filename, newest file, ERP or catalog receipt, scan or tag events,
notification delivery, a passing test, a model score and gate entry. Each is captured evidence at most, as in
Decision 2 of the [document lifecycle](DOCUMENT_LIFECYCLE.md).

## Supersession means impact review, not invalidation

When a newer upstream revision arrives while an older one is authorized, show both; receipt alone changes
nothing. When the newer revision is **authorized** and changes a component or interface, flag the downstream
records that relied on the earlier pin (orders, installation records, test bases) for reconciliation by their
owners. Historical receipt, installation and test facts stay as recorded; earlier acknowledgments and releases
never migrate to a successor.

## Mapping to the release ladder

The [release ladder](RELEASE_LADDER.md) governs work-package moves; this map supplies the stage decisions
that feed it.

| Review outcome | Ladder meaning |
| --- | --- |
| Prerequisites or evidence missing | `conditional` |
| Evidence complete, computed reading with zero blockers, decision not yet made ("ready for review") | `ready`; never `executable` |
| Release by recorded authority with verification evidence | one rung up; `executable` also requires resources and prerequisites |
| Hold | no move |
| Return or reject | `returned`, with reason; rejection is terminal |

## Review checklist

Use per subsystem, component or work package. Tick only when the decision, its evidence and the authority of
the person who made it can be pointed to.

**Header:** subject (subsystem, component or work package); stage and decision under review; exact revision or
configuration pin; evidence references; decision-making resource and authority basis; outcome, decision time,
conditions or expiry.

### L1 Intake and estimate

- [ ] Exact estimate revision and scope basis approved for pricing; priced lines reconcile to it.
- [ ] Catalog cross-references treated as evidence; any substitution separately approved.
- [ ] Exact proposal revision authorized for issue; later scope or price changes approved.
- [ ] Customer acceptance, purchase order or contract, and internal baseline acceptance evidenced separately.

### L2 Construction drawing

- [ ] Exact native revision authorized for a stated issue purpose; latest received and current authorized shown separately.
- [ ] Field rendition bound to that revision; distribution, acknowledgment and PM visibility recorded separately from authorization.
- [ ] On supersession, affected downstream records identified for impact review; history retained.

### L3 Physical component

- [ ] Spend authorized against the exact approved bill of materials or change, traced to purchase order lines.
- [ ] Substitutions and plan-changing shortages carry technical and commercial approvals.
- [ ] Receipt and tagging not treated as dispatch permission; any required staging or shipment release recorded separately.

### L4 Install, commission and integrate

- [ ] Field package released after governing documents, site prerequisites and resource capability and availability were checked.
- [ ] Deviations and any controlled energization or cutover separately authorized; installed configuration recorded independently.

### L5 Test and accept

- [ ] Test basis, criteria and changes approved against the exact installed configuration.
- [ ] Scoped acceptance decision recorded; failures, exceptions and retest obligations remain visible.

### L6 Sign-off

- [ ] Customer sign-off of exact scope recorded where required; internal closeout recorded separately.
- [ ] Closeout set names retained as-built and configuration revisions, handoff evidence and an owner for each open exception.

Mark a non-applicable check `N/A` with a reason; never skip it silently.

## Proposed acceptance tests (not implemented)

Synthetic opaque identities only.

1. No captured fact (status, receipt, scan, pass, score, gate entry) produces a decision or a ladder move.
2. A decision without an exact pin, authority reference or evidence reference is rejected.
3. Approval of one decision type (drawing issue, spend, field release) never satisfies another, even by the same resource.
4. Receipt of a newer upstream revision changes no current authorization and flags nothing.
5. Authorization of a superseding revision flags exactly the downstream records pinned to the earlier revision; their facts are byte-identical afterwards.
6. A subsystem-level L3 or later decision cannot be recorded while any of its components lacks the corresponding stage decision, unless an explicit, authorized scope exclusion exists.
7. Acceptance with exceptions keeps the failing results and exceptions retrievable; no result changes from fail to pass.
8. Customer sign-off and internal closeout are distinct records; neither implies the other.
9. `N/A` without a reason is rejected.

## Open decisions

| Decision | Proposed owner |
| --- | --- |
| Actual delegation of each decision role, per project | coordinator; held in private references |
| Whether subsystem-level gates require all components (test 6) or a declared subset | coordinator |
| Decision expiry and conditional-release semantics | release-policy owner (not yet assigned) |
| Evidence required for energization and cutover decisions | release-policy owner with site authority |
| Crosswalk from stages and records to enterprise systems and fields | coordinator; private references only |

## Limits

Role labels are placeholders. This page does not verify who holds authority, does not define enterprise
system mappings and does not establish that the six stages describe any real organization's process.
Enterprise vocabulary, delegations and system crosswalks stay outside the public tree
(see [DATA_POLICY](../../DATA_POLICY.md)).
