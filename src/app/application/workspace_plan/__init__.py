"""Workspace plan (MVP): ERP projects to workspace structure, access, sizing, registry and migration.

Design source: docs/architecture/WORKSPACE_PLAN.md. Contracts, ports, pure rules, a planner and a guarded executor; no
files, drivers or arrays here.
"""

from .contracts import (CONTRACTS, DISCOVERY_OUTCOME_MEANINGS, MATCH_OUTCOME_MEANINGS,  # noqa: F401
                        RECEIPT_OUTCOME_MEANINGS, SCHEMA_VERSION, AccessPolicy, AccessProposal, CommandReceipt,
                        CommandStatus, Dashboard, DestinationLayout, DryRunReport, ErpProject, ErpProjectLine,
                        ErpSnapshot, ErpUser, ExecutionAuthority, ExecutionReport, Finding, HomeDiscovery,
                        MigrationPlan, ObservedContainer, ObservedSpace, OrgChart, OrgChartEntry, PlannedCommand,
                        Registry, RegistryEntry, SizingDocument, SizingPolicy, SizingReading, TimeCardEntry,
                        UserMatch, WorkspaceInventory)
from .executor import REFUSALS, Refused, execute_plan  # noqa: F401
from .planner import COMMAND_NAMESPACE, make_command, plan_migration, planned_ref  # noqa: F401
from .ports import ErpSource, OrgChartSource, RegistryStore, WorkspaceDestination, WorkspaceObserver  # noqa: F401
from .rules import (build_registry, dashboard, discover_homes, match_users, primary_accounts,  # noqa: F401
                    propose_access, render_sizing_doc, size_project)
from .service import prepare  # noqa: F401

TENSOR_CONTRACTS = ()
