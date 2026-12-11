"""Simulation DTOs live beside existing schemas.py, preserving its imports."""
from typing import Annotated
from pydantic import Field,StringConstraints,model_validator
from app.application.common.contracts import _Frozen
from app.application.simulation.utility_contracts import SimulationBudget,CandidateActionPolicy
from app.application.simulation.dashboard_service import DashboardAssessment,FulfillmentSummary

Opaque = Annotated[str,StringConstraints(pattern=r'^[a-z][a-z0-9_-]{0,95}$')]


class ContractPathsRequest(_Frozen):
    contract_id: Opaque = Field(description='Opaque synthetic contract handle, not a source-system business number.')
    clause_ids: tuple[Opaque,...] = Field(min_length=1,max_length=32,description='Explicit active clause handles within the selected snapshot.')
    candidate_policies: tuple[CandidateActionPolicy,...] = Field(default=(),max_length=256,description='Counterfactual synthetic policies; never executable commands.')
    budget: SimulationBudget = Field(default_factory=SimulationBudget,description='Shared bounded compute policy for this what-if run.')

    @model_validator(mode='after')
    def _limits(self):
        if len(self.candidate_policies)>self.budget.max_candidate_branches:raise ValueError('candidate budget exceeded')
        if len(set(self.clause_ids))!=len(self.clause_ids):raise ValueError('duplicate selected clause')
        return self


__all__=['ContractPathsRequest','DashboardAssessment','FulfillmentSummary']
