"""Workspace plan R7, R9 and R10: turn readings into ordered, content-addressed commands for one region.

Design source: docs/architecture/WORKSPACE_PLAN.md. Pure: the same inputs always give the same command ids and plan
digest. Planning changes nothing.
"""
from __future__ import annotations

from typing import Iterable, Optional
from uuid import UUID, uuid5

from app.application.common.safeguards import canonical_digest

from .contracts import (CONTAINER_ORDER, TIER_CONTAINER, AccessPolicy, AccessProposal, CommandParam,
                        DestinationLayout, ErpSnapshot, Finding, HomeDiscovery, MigrationPlan, OrgChart,
                        PlannedCommand, SizingPolicy, SizingReading, UserMatch, WorkspaceInventory)
from .rules import render_sizing_doc

COMMAND_NAMESPACE = UUID("6f1d2c3a-8b47-5e0a-9c21-4d7e3f9a1b60")
"""Fixed UUIDv5 namespace for command ids. Changing it changes every persisted command id (coordinator decision)."""


def planned_ref(command_id: UUID) -> str:
    """Handle that stands for the container a command will create."""
    return f"plan:{command_id.hex}"


def make_command(kind: str, target: str, params: Optional[dict] = None, depends_on: Iterable[UUID] = (),
                 project_id: Optional[UUID] = None) -> PlannedCommand:
    """Build a command whose id is a UUIDv5 of its fingerprint (R10)."""
    items = sorted((params or {}).items())
    deps = tuple(depends_on)
    fingerprint = canonical_digest({"kind": kind, "target": target, "params": [[k, v] for k, v in items],
                                    "depends_on": [str(d) for d in deps],
                                    "project_id": None if project_id is None else str(project_id)})
    return PlannedCommand(command_id=uuid5(COMMAND_NAMESPACE, fingerprint), fingerprint=fingerprint, kind=kind,
                          target=target, params=tuple(CommandParam(name=k, value=v) for k, v in items),
                          depends_on=deps, project_id=project_id)


def plan_migration(snapshot: ErpSnapshot, chart: OrgChart, inventory: WorkspaceInventory,
                   matches: Iterable[UserMatch], discoveries: Iterable[HomeDiscovery],
                   readings: Iterable[SizingReading], access: Iterable[AccessProposal], access_policy: AccessPolicy,
                   sizing_policy: SizingPolicy, layout: DestinationLayout, region: str) -> MigrationPlan:
    """Plan one region. A partial snapshot or an unmapped region yields findings and no commands."""
    matches, access = tuple(matches), tuple(access)
    found = {d.project_id: d for d in discoveries}
    read = {r.project_id: r for r in readings}
    space_kind = {s.handle: s.kind for s in inventory.spaces}
    header = dict(region=region, snapshot_digest=snapshot.digest(), chart_digest=chart.digest(),
                  inventory_digest=inventory.digest(), access_policy_version=access_policy.version,
                  sizing_policy_version=sizing_policy.version, layout_version=layout.version)
    if snapshot.completeness == "partial":
        return MigrationPlan(**header, findings=(Finding(code="partial_snapshot"),))
    region_space = layout.space_for(region)
    if region_space is None:
        return MigrationPlan(**header, findings=(Finding(code="no_region_space"),))

    commands: list[PlannedCommand] = []
    documents = []
    findings: list[Finding] = [Finding(code="admins_retain_visibility")]

    # R9: personal spaces for full members of the region, visible to their manager.
    owners = {s.owner for s in inventory.spaces if s.kind == "personal"}
    for entry in sorted(chart.entries, key=lambda e: e.person):
        if entry.region != region or entry.membership != "full_member" or entry.person in owners:
            continue
        if entry.manager is None:
            findings.append(Finding(code="no_manager", subject=entry.person))
            continue
        commands.append(make_command("create_personal_space", entry.person,
                                     {"owner": entry.person, "viewer": entry.manager}))

    projects = sorted(snapshot.projects, key=lambda p: str(p.project_id))
    for project in projects:
        if project.region is None:
            findings.append(Finding(code="no_region", project_id=project.project_id))
    in_region = [p for p in projects if p.region == region]
    match_of = {m.user_ref: m for m in matches}
    flagged: set = set()
    for project in in_region:
        for assignment in project.stakeholders:
            m = match_of.get(assignment.user_ref)
            if m is not None and m.outcome != "matched" and m.user_ref not in flagged:
                flagged.add(m.user_ref)
                findings.append(Finding(code=f"user_{m.outcome}", subject=m.user_ref))

    for project in in_region:
        pid = project.project_id
        reading, discovery = read[pid], found[pid]
        if reading.tier is None:
            findings.append(Finding(code=f"tier_{reading.reason}", project_id=pid))
            continue
        if discovery.outcome == "conflict":
            findings.append(Finding(code="home_conflict", project_id=pid))
            continue
        target_kind = TIER_CONTAINER[reading.tier]
        structural: Optional[PlannedCommand] = None
        if discovery.outcome == "not_found":
            parent = layout.calendar_list if target_kind == "task" else region_space
            structural = make_command("create_container", parent, {"kind": target_kind, "project": str(pid)},
                                      project_id=pid)
        else:
            home_kind = discovery.home_kind
            if CONTAINER_ORDER.index(home_kind) > CONTAINER_ORDER.index(target_kind):
                findings.append(Finding(code="home_larger_than_tier", project_id=pid, subject=discovery.home))
                target_kind = home_kind
            parent = layout.calendar_list if target_kind == "task" else region_space
            if home_kind != target_kind:
                structural = make_command("promote_container", discovery.home,
                                          {"kind": target_kind, "parent": parent, "link_from": discovery.home},
                                          project_id=pid)
            else:
                in_place = space_kind.get(discovery.home_space) == "calendar" if target_kind == "task" \
                    else discovery.home_space == region_space
                if not in_place:
                    structural = make_command("relocate_container", discovery.home,
                                              {"kind": target_kind, "parent": parent}, project_id=pid)
        if structural is not None:
            commands.append(structural)
            ref, deps = planned_ref(structural.command_id), (structural.command_id,)
        else:
            ref, deps = discovery.home, ()
        document = render_sizing_doc(reading)
        documents.append(document)
        commands.append(make_command("attach_sizing_doc", ref, {"doc_digest": document.digest}, deps, pid))
        for proposal in (a for a in access if a.project_id == pid):
            commands.append(make_command("set_access", ref, {"person": proposal.person, "level": proposal.level},
                                         deps, pid))
        commands.append(make_command("tag_container", ref, {"region": region, "tier": reading.tier}, deps, pid))

    return MigrationPlan(**header, commands=tuple(commands), documents=tuple(documents), findings=tuple(findings))
