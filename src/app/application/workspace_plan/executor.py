"""Workspace plan R11: apply an authorized plan with an idempotency ledger and reconcile-before-retry.

Design source: docs/architecture/WORKSPACE_PLAN.md. No exactly-once external write is assumed. An outcome that cannot
be verified stops execution; it is never retried blindly.
"""
from __future__ import annotations

from datetime import datetime

from app.application.common.safeguards import IdempotencyLedger

from .contracts import CommandReceipt, ExecutionAuthority, ExecutionReport, MigrationPlan
from .ports import WorkspaceDestination

REFUSALS = {
    "authority_plan_mismatch": "The authority names another plan digest.",
    "authority_region_mismatch": "The authority names another region.",
    "authority_after_execution": "The authority was decided after the execution time.",
    "naive_time": "Execution time must be timezone-aware.",
}
SUCCESS = ("applied", "already_applied")


class Refused(Exception):
    """Execution refused before any call to the destination. ``code`` is a key of REFUSALS."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def execute_plan(plan: MigrationPlan, authority: ExecutionAuthority, destination: WorkspaceDestination,
                 ledger: IdempotencyLedger, *, at: datetime) -> tuple[ExecutionReport, IdempotencyLedger]:
    """Apply ``plan`` in order. Returns the report and the new ledger; pass the ledger to the next run."""
    if at.tzinfo is None:
        raise Refused("naive_time")
    if authority.plan_digest != plan.digest():
        raise Refused("authority_plan_mismatch")
    if authority.region != plan.region:
        raise Refused("authority_region_mismatch")
    if authority.decided_at > at:
        raise Refused("authority_after_execution")
    done = {key for key, _, receipt in ledger.entries
            if isinstance(receipt, CommandReceipt) and receipt.outcome in SUCCESS}
    receipts: list[CommandReceipt] = []
    replayed = []

    def stop(command_id, reason):
        return ExecutionReport(plan_digest=plan.digest(), decision_id=authority.decision_id,
                               receipts=tuple(receipts), replayed=tuple(replayed), stopped_at=command_id,
                               stop_reason=reason), ledger

    for command in plan.commands:
        key = str(command.command_id)
        decision = ledger.decide(key, command.fingerprint)
        if decision.kind == "replay":
            replayed.append(command.command_id)
            continue
        if decision.kind == "key_reuse":
            return stop(command.command_id, "command_key_reuse")
        if any(str(dep) not in done for dep in command.depends_on):
            return stop(command.command_id, "dependency_not_applied")
        try:
            status = destination.status(command)
        except Exception:  # noqa: BLE001 - adapter failures become a safe code; raw text is never kept
            receipts.append(CommandReceipt(command_id=command.command_id, outcome="unknown",
                                           reason="reconcile_unavailable"))
            return stop(command.command_id, "reconcile_unavailable")
        if status.command_id != command.command_id or status.outcome == "unknown":
            receipts.append(CommandReceipt(command_id=command.command_id, outcome="unknown",
                                           reason="reconcile_unavailable"))
            return stop(command.command_id, "reconcile_unavailable")
        if status.outcome == "applied":
            receipt = CommandReceipt(command_id=command.command_id, outcome="already_applied",
                                     destination_handle=status.destination_handle)
        else:
            try:
                receipt = destination.apply(command)
            except Exception:  # noqa: BLE001 - an unverified write is unknown, never a success or a retry
                receipt = CommandReceipt(command_id=command.command_id, outcome="unknown", reason="destination_error")
            if receipt.command_id != command.command_id:
                receipt = CommandReceipt(command_id=command.command_id, outcome="unknown", reason="receipt_mismatch")
        receipts.append(receipt)
        if receipt.outcome not in SUCCESS:
            return stop(command.command_id, receipt.reason or receipt.outcome)
        ledger = ledger.record(key, command.fingerprint, receipt)
        done.add(key)
    return ExecutionReport(plan_digest=plan.digest(), decision_id=authority.decision_id, receipts=tuple(receipts),
                           replayed=tuple(replayed)), ledger
