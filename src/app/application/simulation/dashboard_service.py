"""Read-only server-side snapshot orchestration; no HTTP or adapter imports."""
from __future__ import annotations
from typing import Protocol
from pydantic import Field, model_validator
from app.application.common.contracts import _Frozen
from app.domain.contract.requirements import opaque
from .utility_contracts import CandidateActionPolicy,ClauseScenario,SimulationBudget,UtilityReceipt
from .markov_evaluator import PathFulfillmentProjection


class SnapshotReadError(RuntimeError):
    """Sanitized server-side artifact/decoder failure, not a client validation error."""


class ContractSnapshot(_Frozen):
    contract_id: str = Field(description='Opaque public contract handle supplied by a synthetic snapshot provider.')
    revision: str = Field(description='Exact opaque snapshot revision.')
    source_digest: str = Field(pattern='^[0-9a-f]{64}$',description='Digest-pinned synthetic source snapshot.')
    scenarios: tuple[ClauseScenario,...] = Field(max_length=32,description='Active synthetic clause models and explicit prerequisite sets.')
    basis: str = Field(default='synthetic',description='Only synthetic snapshots are accepted in this slice.')

    @model_validator(mode='after')
    def _scope(self):
        opaque(self.contract_id);opaque(self.revision)
        if self.basis!='synthetic':raise ValueError('only synthetic snapshots are enabled')
        if len({s.clause.clause_id for s in self.scenarios})!=len(self.scenarios):raise ValueError('duplicate active clause')
        if any(s.clause.contract_id!=self.contract_id for s in self.scenarios):raise ValueError('clause outside snapshot contract')
        return self


class SimulationSnapshotPort(Protocol):
    def get(self,contract_id: str) -> ContractSnapshot | None: ...


class DashboardAssessment(_Frozen):
    contract_id: str = Field(description='Opaque contract handle.')
    snapshot_revision: str = Field(description='Exact server snapshot revision evaluated.')
    source_digest: str = Field(pattern='^[0-9a-f]{64}$',description='Digest of the source snapshot, not a generated model confidence.')
    receipt: UtilityReceipt = Field(description='All candidate outcomes, budgets and explicit no-authority flags.')


class FulfillmentSummary(_Frozen):
    contract_id: str = Field(description='Opaque contract handle.')
    snapshot_revision: str = Field(description='Exact synthetic baseline revision.')
    source_digest: str = Field(pattern='^[0-9a-f]{64}$',description='Digest-pinned baseline snapshot.')
    projections: tuple[PathFulfillmentProjection,...] = Field(description='Modeled baseline readings, not actual contract status.')


class SimulationDashboardService:
    """Read-only facade. No staging method exists here by construction."""
    def __init__(self,snapshots: SimulationSnapshotPort,evaluator,solver):
        self.snapshots=snapshots;self.evaluator=evaluator;self.solver=solver

    def _snapshot(self,contract_id):
        opaque(contract_id)
        try:
            snapshot=self.snapshots.get(contract_id)
        except Exception:
            raise SnapshotReadError('snapshot unavailable') from None
        if snapshot is None:raise LookupError('snapshot not found')
        # Revalidate provider output rather than trust unvalidated model_copy instances.
        try:
            snapshot=ContractSnapshot.model_validate(snapshot.model_dump())
        except Exception:
            raise SnapshotReadError('snapshot unavailable') from None
        if snapshot.contract_id!=contract_id:raise LookupError('snapshot not found')
        return snapshot

    def evaluate(self,contract_id,clause_ids,policies,budget):
        snapshot=self._snapshot(contract_id)
        if len(set(clause_ids))!=len(clause_ids):raise ValueError('duplicate selected clause')
        selected={s.clause.clause_id:s for s in snapshot.scenarios}
        if not clause_ids or any(c not in selected for c in clause_ids):raise LookupError('clause not found')
        if any(p.clause_id not in clause_ids for p in policies):raise ValueError('policy outside selected clauses')
        receipt=self.evaluator.evaluate(tuple(selected[c] for c in clause_ids),policies,budget)
        return DashboardAssessment(contract_id=contract_id,snapshot_revision=snapshot.revision,
            source_digest=snapshot.source_digest,receipt=receipt)

    def summary(self,contract_id,horizon=12):
        from time import monotonic
        snapshot=self._snapshot(contract_id)
        # One shared deadline for all active baseline clauses, not a per-clause reset.
        deadline=monotonic()+0.250
        projections=tuple(self.solver.solve(s.baseline,s.clause.clause_id,horizon,deadline) for s in snapshot.scenarios)
        return FulfillmentSummary(contract_id=contract_id,snapshot_revision=snapshot.revision,
            source_digest=snapshot.source_digest,projections=projections)
