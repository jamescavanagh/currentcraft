"""Workspace plan ports. Array-free Protocols; implementations live in infrastructure or private adapter packages.

Design source: docs/architecture/WORKSPACE_PLAN.md. A live implementation that is not configured fails closed; it never
falls back to a synthetic adapter.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from .contracts import CommandReceipt, CommandStatus, ErpSnapshot, OrgChart, PlannedCommand, Registry, \
    WorkspaceInventory


@runtime_checkable
class ErpSource(Protocol):
    """Read-only extraction of sanitized projects, lines, time cards and users (R1)."""

    def extract(self) -> ErpSnapshot: ...


@runtime_checkable
class OrgChartSource(Protocol):
    """Read-only org chart with opaque match keys (R2)."""

    def load(self) -> OrgChart: ...


@runtime_checkable
class WorkspaceObserver(Protocol):
    """Read-only observation of spaces and containers with the external keys they carry (R3)."""

    def observe(self) -> WorkspaceInventory: ...


@runtime_checkable
class WorkspaceDestination(Protocol):
    """Applies planned commands (R11).

    ``status`` reconciles a command by its id before any write and answers ``unknown`` when it cannot. ``apply``
    performs one command with the command id as idempotency key where the destination supports it, and returns a
    verified receipt, never a bare job or queue acknowledgment.
    """

    def status(self, command: PlannedCommand) -> CommandStatus: ...

    def apply(self, command: PlannedCommand) -> CommandReceipt: ...


@runtime_checkable
class RegistryStore(Protocol):
    """Holds the central registry (R8)."""

    def save(self, registry: Registry) -> str: ...

    def load(self) -> Registry | None: ...
