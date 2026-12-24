"""In-memory workspace destination for dry runs and conformance tests.

It keeps applied command ids and the handles it minted, answers ``status`` from that record, and can be told to
reject, lose or fail on chosen commands so the executor's stop rules can be exercised. It is not a live destination.
"""
from __future__ import annotations

from typing import Iterable
from uuid import UUID

from app.application.workspace_plan.contracts import CommandReceipt, CommandStatus, PlannedCommand


class InMemoryDestination:
    def __init__(self, *, reject: Iterable[UUID] = (), unknown_status: Iterable[UUID] = (),
                 fail_apply: Iterable[UUID] = ()):
        self.applied: dict[UUID, str] = {}
        self.calls: list[tuple[str, UUID]] = []
        self._reject, self._unknown, self._fail = set(reject), set(unknown_status), set(fail_apply)

    def status(self, command: PlannedCommand) -> CommandStatus:
        self.calls.append(("status", command.command_id))
        if command.command_id in self._unknown:
            return CommandStatus(command_id=command.command_id, outcome="unknown")
        handle = self.applied.get(command.command_id)
        if handle is None:
            return CommandStatus(command_id=command.command_id, outcome="absent")
        return CommandStatus(command_id=command.command_id, outcome="applied", destination_handle=handle)

    def apply(self, command: PlannedCommand) -> CommandReceipt:
        self.calls.append(("apply", command.command_id))
        if command.command_id in self._fail:
            raise RuntimeError("synthetic transport failure")
        if command.command_id in self._reject:
            return CommandReceipt(command_id=command.command_id, outcome="rejected", reason="destination_refused")
        handle = self.applied.setdefault(command.command_id, f"mem:{command.command_id.hex[:16]}")
        return CommandReceipt(command_id=command.command_id, outcome="applied", destination_handle=handle)

    def writes(self) -> int:
        return sum(1 for kind, _ in self.calls if kind == "apply")
