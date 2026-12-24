"""Workspace plan rules R2 to R8. Pure functions over contracts: no I/O, no clock, no randomness.

Design source: docs/architecture/WORKSPACE_PLAN.md. Every output is a reading or a proposal; nothing here changes a
workspace, grants a permission or approves a project.
"""
from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Iterable, Optional
from uuid import UUID

from .contracts import (ACCESS_ORDER, CONTAINER_ORDER, TIER_CONTAINER, THIRD_PARTY, AccessPolicy, AccessProposal,
                        CategoryTotal, CountCell, Dashboard, ErpProject, ErpSnapshot, HomeDiscovery, OrgChart,
                        Registry, RegistryEntry, ResourceHours, SizingDocument, SizingPolicy, SizingReading,
                        UserMatch, WorkspaceInventory)

CATEGORY_ORDER = ("internal_labor", "outsourced_labor", "vendor_service", "equipment", "material", "travel", "other")


# --- R2 -----------------------------------------------------------------------------------------------------------

def primary_accounts(snapshot: ErpSnapshot) -> dict[str, Optional[str]]:
    """Map every user handle to its primary account handle, or None when it cannot be resolved (R2).

    Accounts sharing a match key belong to one person. The single primary wins; a lone account is its own primary;
    two primaries, or several secondaries without a primary, resolve to None. A user without a key maps to itself.
    """
    groups: dict[str, list] = defaultdict(list)
    out: dict[str, Optional[str]] = {}
    for user in snapshot.users:
        if user.match_key is None:
            out[user.user_ref] = user.user_ref
        else:
            groups[user.match_key].append(user)
    for accounts in groups.values():
        primaries = [u for u in accounts if u.account_role == "primary"]
        if len(primaries) == 1:
            resolved = primaries[0].user_ref
        elif not primaries and len(accounts) == 1:
            resolved = accounts[0].user_ref
        else:
            resolved = None
        for user in accounts:
            out[user.user_ref] = resolved
    return out


def match_users(snapshot: ErpSnapshot, chart: OrgChart) -> tuple[UserMatch, ...]:
    """Match each ERP user to exactly one org chart person by opaque key equality, sorted by user handle.

    A secondary account matches the same person as its primary and records the primary it resolves to.
    """
    by_key: dict[str, list[str]] = defaultdict(list)
    for entry in chart.entries:
        by_key[entry.match_key].append(entry.person)
    primary_of = primary_accounts(snapshot)
    out = []
    for user in sorted(snapshot.users, key=lambda u: u.user_ref):
        if user.match_key is None:
            out.append(UserMatch(user_ref=user.user_ref, outcome="no_key"))
            continue
        people = by_key.get(user.match_key, [])
        primary = primary_of[user.user_ref]
        if len(people) == 1 and primary is not None:
            out.append(UserMatch(user_ref=user.user_ref, outcome="matched", person=people[0], primary_user=primary))
        else:
            out.append(UserMatch(user_ref=user.user_ref,
                                 outcome="unmatched" if not people and primary is not None else "ambiguous"))
    return tuple(out)


# --- R3 -----------------------------------------------------------------------------------------------------------

def discover_homes(snapshot: ErpSnapshot, inventory: WorkspaceInventory) -> tuple[HomeDiscovery, ...]:
    """Find each project's home by exact external key equality, sorted by project id. Names are never compared."""
    by_key = defaultdict(list)
    for container in inventory.containers:
        if container.external_key is not None:
            by_key[(container.external_key.namespace, container.external_key.key)].append(container)
    out = []
    for project in sorted(snapshot.projects, key=lambda p: str(p.project_id)):
        matches = by_key.get((project.external_key.namespace, project.external_key.key), [])
        dedicated = sorted((c for c in matches if c.kind in ("list", "folder") and c.dedicated), key=lambda c: c.handle)
        tasks = sorted((c for c in matches if c.kind == "task"), key=lambda c: c.handle)
        qualifying = dedicated or tasks
        if not qualifying:
            out.append(HomeDiscovery(project_id=project.project_id, outcome="not_found"))
        elif len(qualifying) > 1:
            out.append(HomeDiscovery(project_id=project.project_id, outcome="conflict",
                                     candidates=tuple(c.handle for c in qualifying)))
        else:
            home = qualifying[0]
            out.append(HomeDiscovery(project_id=project.project_id, outcome="found", home=home.handle,
                                     home_kind=home.kind, home_space=home.space, candidates=(home.handle,)))
    return tuple(out)


# --- R4 -----------------------------------------------------------------------------------------------------------

def propose_access(snapshot: ErpSnapshot, chart: OrgChart, matches: Iterable[UserMatch],
                   policy: AccessPolicy) -> tuple[AccessProposal, ...]:
    """Default deny; highest applying level wins; every applying rule id kept. Sorted by (project, person)."""
    person_of = {m.user_ref: m.person for m in matches if m.outcome == "matched"}
    out = []
    for project in sorted(snapshot.projects, key=lambda p: str(p.project_id)):
        grants: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for assignment in project.stakeholders:
            person = person_of.get(assignment.user_ref)
            if person is None:
                continue
            for rule in policy.role_rules:
                if rule.role == assignment.role:
                    grants[person].append((rule.rule_id, rule.level))
        if project.region is not None:
            for entry in chart.entries:
                if entry.region != project.region:
                    continue
                for rule in policy.region_rules:
                    if entry.membership in rule.memberships:
                        grants[entry.person].append((rule.rule_id, rule.level))
        for person in sorted(grants):
            level = max((lvl for _, lvl in grants[person]), key=ACCESS_ORDER.index)
            if level == "none":
                continue
            out.append(AccessProposal(project_id=project.project_id, person=person, level=level,
                                      rule_ids=tuple(sorted({rid for rid, _ in grants[person]})),
                                      policy_version=policy.version))
    return tuple(out)


# --- R5 -----------------------------------------------------------------------------------------------------------

def size_project(snapshot: ErpSnapshot, project_id: UUID, policy: SizingPolicy, *,
                 snapshot_digest: Optional[str] = None) -> SizingReading:
    """Read a tier from comparable lines and time cards under a versioned policy. Inclusive thresholds."""
    if not any(p.project_id == project_id for p in snapshot.projects):
        raise KeyError("project not in snapshot")
    digest = snapshot_digest or snapshot.digest()
    lines = [line for line in snapshot.lines if line.project_id == project_id]
    comparable = [line for line in lines if line.basis == policy.basis and line.currency == policy.currency]
    excluded = len(lines) - len(comparable)
    sums: dict[str, Decimal] = defaultdict(Decimal)
    counts: Counter = Counter()
    for line in comparable:
        sums[line.category] += line.amount
        counts[line.category] += 1
    totals = tuple(CategoryTotal(category=c, amount=sums[c], line_count=counts[c]) for c in CATEGORY_ORDER if counts[c])
    total = sum((t.amount for t in totals), Decimal(0))
    third = sum((sums[c] for c in THIRD_PARTY), Decimal(0))
    share = third / total if total else Decimal(0)
    primary_of = primary_accounts(snapshot)
    per_user: dict[str, Decimal] = defaultdict(Decimal)
    for entry in snapshot.time_cards:
        if entry.project_id == project_id:
            per_user[primary_of[entry.user_ref] or entry.user_ref] += entry.hours
    hours = sum(per_user.values(), Decimal(0))
    if excluded:
        tier, reason = None, "not_comparable"
    elif not lines and not per_user:
        tier, reason = None, "no_evidence"
    else:
        is_project = total >= policy.project_amount or hours >= policy.project_hours
        is_major = is_project and total >= policy.major_amount and share >= policy.major_third_party_share
        tier = "major_project" if is_major else "project" if is_project else "opportunity"
        reason = "sized"
    return SizingReading(project_id=project_id, tier=tier, reason=reason, policy_id=policy.policy_id,
                         policy_version=policy.version, basis=policy.basis, currency=policy.currency, totals=totals,
                         total_amount=total, third_party_amount=third, third_party_share=share, hours=hours,
                         resource_hours=tuple(ResourceHours(user_ref=u, hours=per_user[u]) for u in sorted(per_user)),
                         excluded_lines=excluded, provisional=snapshot.completeness == "partial",
                         snapshot_digest=digest)


# --- R6 -----------------------------------------------------------------------------------------------------------

def render_sizing_doc(reading: SizingReading) -> SizingDocument:
    """Markdown body with totals, hours, tier and provenance. Opaque handles only; no external key or names."""
    tier = reading.tier or "none"
    rows = [f"| {t.category} | {t.line_count} | {t.amount} |" for t in reading.totals] or ["| none | 0 | 0 |"]
    hours = [f"| {r.user_ref} | {r.hours} |" for r in reading.resource_hours] or ["| none | 0 |"]
    body = "\n".join([
        f"# Project sizing: {reading.project_id}",
        "",
        f"Proposed tier: **{tier}** ({reading.reason}). This is a reading under sizing policy "
        f"{reading.policy_id} v{reading.policy_version}, not an approval or a commercial value.",
        "",
        f"- Basis and currency: {reading.basis} {reading.currency}",
        f"- Total: {reading.total_amount}",
        f"- Third-party amount: {reading.third_party_amount} (share {reading.third_party_share:.4f})",
        f"- Hours: {reading.hours}",
        f"- Lines in another basis or currency: {reading.excluded_lines}",
        f"- Provisional (partial snapshot): {'yes' if reading.provisional else 'no'}",
        f"- Snapshot digest: {reading.snapshot_digest}",
        "",
        "## Lines by category",
        "",
        "| Category | Lines | Amount |",
        "| --- | --- | --- |",
        *rows,
        "",
        "## Hours by resource",
        "",
        "| Resource | Hours |",
        "| --- | --- |",
        *hours,
        "",
    ])
    return SizingDocument(project_id=reading.project_id, markdown=body,
                          digest=hashlib.sha256(body.encode("utf-8")).hexdigest())


# --- R8 -----------------------------------------------------------------------------------------------------------

def tags_for(project: ErpProject, reading: Optional[SizingReading]) -> tuple[str, ...]:
    tags = {f"region:{project.region or 'none'}", f"tier:{(reading.tier if reading else None) or 'none'}"}
    return tuple(sorted(tags))


def build_registry(snapshot: ErpSnapshot, inventory: WorkspaceInventory, discoveries: Iterable[HomeDiscovery],
                   readings: Iterable[SizingReading], sizing_policy: SizingPolicy) -> Registry:
    found = {d.project_id: d for d in discoveries}
    read = {r.project_id: r for r in readings}
    entries = []
    for project in sorted(snapshot.projects, key=lambda p: str(p.project_id)):
        d, r = found[project.project_id], read.get(project.project_id)
        tier = r.tier if r else None
        entries.append(RegistryEntry(project_id=project.project_id, region=project.region, tier=tier,
                                     discovery=d.outcome, home=d.home, home_kind=d.home_kind,
                                     target_kind=TIER_CONTAINER[tier] if tier else None,
                                     tags=tags_for(project, r)))
    return Registry(snapshot_digest=snapshot.digest(), inventory_digest=inventory.digest(),
                    sizing_policy_version=sizing_policy.version, entries=tuple(entries))


def dashboard(registry: Registry, matches: Iterable[UserMatch]) -> Dashboard:
    by_rt = Counter((e.region or "none", e.tier or "none") for e in registry.entries)
    by_d = Counter((e.discovery,) for e in registry.entries)
    return Dashboard(registry_digest=registry.digest(),
                     by_region_tier=tuple(CountCell(key=k, count=v) for k, v in sorted(by_rt.items())),
                     by_discovery=tuple(CountCell(key=k, count=v) for k, v in sorted(by_d.items())),
                     users_unresolved=sum(1 for m in matches if m.outcome != "matched"))


def container_rank(kind: str) -> int:
    return CONTAINER_ORDER.index(kind)
