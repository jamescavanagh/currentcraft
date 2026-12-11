---
title: Versioned entity and scaffold boundary
version: 0.1.0
tags: [domain, identity, versioning]
status: implementation-proposal
---

# Versioned entity and scaffold boundary

[The enterprise v1 slice](V1_DOMAIN.md) distinguishes implemented capture proposals from unreviewed placeholders. This refactor makes that distinction explicit in the Python type hierarchy: `VersionedEntity` and `ScaffoldRecord` independently derive from Pydantic `BaseModel`. `ScaffoldRecord` remains available to placeholders. `Resource` remains a `VersionedEntity`, and `Employee`, `Contributor`, and `Agent` remain sibling `Resource` types. The base-class change applies to all existing `VersionedEntity` subclasses, not just workforce.

## Compatibility rules

- Keep import paths, model fields and defaults, generated schemas, opaque UUID identities, serialization, and record-version behavior unchanged. This is not a payload migration. An ancestry check against `ScaffoldRecord` is not a contract for versioned entities.
- Retain frozen models, strict positive record versions, rejection of extra fields and duplicate references, and the existing entity definition guard. No class is semantically accepted by changing its parent.
- Keep resource authority deny-by-default. No new workforce fields, permissions, writes, or deployments are introduced.

## Acceptance checks

- Domain regression tests prove that the versioned base and resource family are no longer scaffold subclasses, yet resource records retain their existing identity, captured payload shape and guard behavior through serialization and reload.
- Exercise the existing enterprise snapshot, schema parity, and Employee placement replay suites. Generated contracts must remain unchanged; any schema or wire drift blocks merge.
