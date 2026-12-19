---
title: Project link primary promotion
version: 0.5.0
tags: [currentcraft, architecture, project-link, reconciliation]
status: specified, not implemented
---

# Project link primary promotion

> [!warning] Status: specified, not implemented
> This is a design amendment to [Project link and reconciliation](PROJECT_LINK.md). The existing task-only contracts and delegate tests do not implement this transition. Where they differ, this amendment defines the intended promotion behavior; other binding rules are unchanged.

## Purpose

An opportunity can start as a planning work item that someone tracks time against, or as a placeholder in a shared calendar. When a dedicated project list or folder is created with the project number, that container is the high-confidence delivery home. Keep continuity from the planning item to the delivery container without making people confirm an unambiguous promotion manually.

## Entities and rules

1. **Different primary target kinds.** A primary target can be a work item, a list, or a folder. The early planning item can start as a candidate. Its existence, calendar location, or time entries do not by themselves confirm a project link or authorize release. A target is represented by its kind and an opaque handle; a project number is matching evidence, never the target's identity or a public response field.
2. **High-confidence evidence.** An observed list or folder dedicated to the project and carrying the exact project number is a high-confidence successor. A shared container, a fuzzy name match, or a missing or mismatched number is not sufficient. Deployment-specific evidence extraction stays in a private adapter; this rule consumes typed evidence. Do not infer a new project identity from container text.
3. **No manual step for an unambiguous promotion.** The configured, versioned promotion rule can activate a single qualifying successor without a per-transition delegate decision. Low confidence or competing qualifying successors require delegate review. A shared parent and dedicated child are not automatically two candidates: only targets shown to be dedicated qualify. If both qualify, do not break the tie by preferring list or folder. Leave the current primary unchanged while review is pending.
4. **One active primary, one recorded transition.** Replacing an active primary supersedes the old target and installs the successor in one aggregate change. If the planning item was only a candidate, installing the successor must not invent a prior confirmation. Keep the original target and its history. Do not delete, move, or rewrite the source task or its time entries, and do not move time entries to the successor. Preserve existing identity and cross-link uniqueness protections. Do not leave a partial change if a guard refuses the transition.
5. **Evidence and retries.** Record the prior target (if any), successor kind and opaque handle, evidence reference, and policy version or delegate decision, as applicable. A replay of the same promotion is a no-op. A policy-driven transition is not a human confirmation and must not fabricate a delegate or an approval record.

## Acceptance cases

| Case | Expected outcome |
| --- | --- |
| Planning item alone, with or without time entries | Can be a candidate; no promotion or approval inferred. |
| One dedicated list carrying the exact project number | Becomes primary without manual confirmation; an existing primary planning target is superseded in the same change. |
| One dedicated folder carrying the exact project number | Same behavior as a list. |
| Early planning target was still a candidate | Install the qualifying container without upgrading the old candidate or inventing a decision. |
| Matching number on a shared container; missing number; mismatched number; fuzzy title only | No automatic promotion; current primary remains unchanged. |
| Two qualifying containers, including one list and one folder | Hold for delegate review; do not select a winner. |
| Qualifying successor already bound elsewhere, or commit rejected by a revision guard | No partial supersession; current primary and history remain unchanged. |
| Repeat the same successful promotion | No new revision or duplicate history. |
| Successful transition | Reports expose opaque handles and typed provenance only; no source mutation or time-entry transfer. |

## Not claimed

No runtime implementation, adapter, migration, source writeback, time tracking integration, project release, or customer approval. Existing delegate test results are not evidence that primary promotion works.
