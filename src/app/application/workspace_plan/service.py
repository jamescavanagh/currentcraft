"""Workspace plan use case: read the three sources and compute a dry-run report for one region.

Design source: docs/architecture/WORKSPACE_PLAN.md. Reads only. The composition root supplies the sources, policies
and layout; this module never looks up configuration or credentials.
"""
from __future__ import annotations

from .contracts import AccessPolicy, DestinationLayout, DryRunReport, SizingPolicy
from .planner import plan_migration
from .ports import ErpSource, OrgChartSource, WorkspaceObserver
from .rules import build_registry, dashboard, discover_homes, match_users, propose_access, size_project


def prepare(erp: ErpSource, charts: OrgChartSource, observer: WorkspaceObserver, access_policy: AccessPolicy,
            sizing_policy: SizingPolicy, layout: DestinationLayout, region: str) -> DryRunReport:
    """Steps 1 to 8 as a read-only report. Applying the plan is a separate, authorized call to execute_plan."""
    snapshot, chart, inventory = erp.extract(), charts.load(), observer.observe()
    digest = snapshot.digest()
    matches = match_users(snapshot, chart)
    discoveries = discover_homes(snapshot, inventory)
    access = propose_access(snapshot, chart, matches, access_policy)
    readings = tuple(size_project(snapshot, p.project_id, sizing_policy, snapshot_digest=digest)
                     for p in sorted(snapshot.projects, key=lambda p: str(p.project_id)))
    registry = build_registry(snapshot, inventory, discoveries, readings, sizing_policy)
    plan = plan_migration(snapshot, chart, inventory, matches, discoveries, readings, access, access_policy,
                          sizing_policy, layout, region)
    return DryRunReport(region=region, matches=matches, discoveries=discoveries, access=access, readings=readings,
                        registry=registry, dashboard=dashboard(registry, matches), plan=plan)
