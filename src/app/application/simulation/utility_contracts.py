"""Closed, array-free utility contracts shared with the read-only API shell."""
from __future__ import annotations
from decimal import Decimal
from typing import Literal, Protocol
from pydantic import Field, model_validator
from app.application.common.contracts import _Frozen
from app.domain.contract.requirements import CommercialContractClause, RequirementGraph, opaque
from app.domain.contract.markov_path import MarkovChain
from .markov_evaluator import PathFulfillmentProjection,reject_unknown_domain_fields


class SimulationBudget(_Frozen):
    max_horizon_epochs: int = Field(default=12,ge=1,le=120,strict=True,description='Finite horizon, not eventual absorption time.')
    max_candidate_branches: int = Field(default=16,ge=1,le=256,strict=True,description='Hard total candidate limit; never silently truncate.')
    max_wall_clock_ms: int = Field(default=250,ge=10,le=5000,strict=True,description='Cooperative whole-run wall budget; NumPy calls are not hard preemptible.')
    discount_factor_gamma: Decimal = Field(default=Decimal('0.95'),gt=0,le=1,allow_inf_nan=False,description='Unitless Decimal discount factor per declared synthetic epoch.')


class ClauseScenario(_Frozen):
    clause: CommercialContractClause = Field(description='Synthetic monetary target; never legal fulfillment or execution authority.')
    requirements: RequirementGraph = Field(description='Explicit mandatory prerequisite AND basis, separate from the target deliverable; no averaging of prerequisites.')
    baseline: MarkovChain = Field(description='Declared synthetic kernel, not inferred from evidence scores or sparse adjacency.')
    committed_cost: Decimal = Field(default=Decimal('0'),ge=0,allow_inf_nan=False,description='Already committed money in the clause currency.')
    success_value: Decimal = Field(ge=0,allow_inf_nan=False,description='Explicit monetary scale for scenario success utility.')
    damages_enabled: bool = Field(default=False,strict=True,description='Explicit hypothetical blocked-occupancy penalty; not a legal entitlement.')

    @model_validator(mode='before')
    @classmethod
    def _closed_domain(cls,value):
        if isinstance(value,dict):
            for name,typ in (('clause',CommercialContractClause),('requirements',RequirementGraph),('baseline',MarkovChain)):
                reject_unknown_domain_fields(value.get(name),typ)
        return value


class CandidateActionPolicy(_Frozen):
    policy_id: str = Field(description='Opaque candidate identity.')
    clause_id: str = Field(description='Opaque target clause identity.')
    baseline_revision: str = Field(description='Exact baseline model revision being compared.')
    action_type: Literal['SUBSTITUTES_FOR','RESEQUENCE_WBS','EXPEDITE_PO','SYNTHETIC'] = Field(description='Hypothetical action kind, never an executable command.')
    estimated_cost_delta: Decimal = Field(allow_inf_nan=False,description='Incremental money at epoch zero, in the stated currency.')
    currency: str = Field(pattern='^[A-Z]{3}$',description='Explicit cost currency; must equal clause currency.')
    proposed_edges: tuple[str,...] = Field(default=(),max_length=4096,description='Opaque proposed source edge identities; not themselves a transition kernel.')
    has_verified_evidence: bool = Field(strict=True,description='Synthetic verification assertion; real verifier integration is not implemented.')
    evidence_refs: tuple[str,...] = Field(default=(),max_length=4096,description='Opaque evidence sidecars required in addition to the verification assertion.')
    chain: MarkovChain = Field(description='Explicit counterfactual kernel; same modeled state semantics as baseline.')
    epoch_costs: tuple[Decimal,...] = Field(max_length=120,description='Nonnegative expected regulatory money costs at epochs 0 through horizon-1.')

    @model_validator(mode='before')
    @classmethod
    def _closed_domain(cls,value):
        if isinstance(value,dict):reject_unknown_domain_fields(value.get('chain'),MarkovChain)
        return value

    @model_validator(mode='after')
    def _identity(self):
        for x in (self.policy_id,self.clause_id,self.baseline_revision,*self.proposed_edges,*self.evidence_refs):opaque(x)
        if len(set(self.proposed_edges))!=len(self.proposed_edges) or len(set(self.evidence_refs))!=len(self.evidence_refs):raise ValueError('duplicate policy references')
        if any(not v.is_finite() or v<0 for v in self.epoch_costs):raise ValueError('epoch costs must be finite nonnegative Decimal')
        return self


class AgenticUtilityScore(_Frozen):
    policy_id: str = Field(description='Opaque policy identity.')
    clause_id: str = Field(description='Opaque clause identity.')
    expected_regulatory_cost: Decimal | None = Field(default=None,description='Discounted expected epoch money, never mixed directly with probability.')
    expected_liquidated_damages: Decimal | None = Field(default=None,description='Explicit scenario penalty from discounted cumulative terminal-blocked occupancy.')
    contract_fulfillment_prob: float | None = Field(default=None,ge=0,le=1,allow_inf_nan=False,description='Finite-horizon modeled fulfilled probability; None means not evaluated.')
    net_agentic_utility: Decimal | None = Field(default=None,description='Monetary success value minus costs and declared penalties; None means not ranked.')
    guardrail_passed: bool = Field(description='Prerequisites and input policies passed; not execution authority.')
    rejection_reason: Literal['unverified_evidence','budget_exceeded','prerequisites_unmet','scope_mismatch','invalid_model','compute_budget_exhausted','horizon_exhausted','below_target'] | None = Field(default=None,description='Sanitized rejection/incompletion code; no raw exception text.')
    projection: PathFulfillmentProjection | None = Field(default=None,description='Full modeled probability/provenance reading, when solved.')
    authorizes_execution: Literal[False] = Field(default=False,description='A utility score cannot authorize an action.')
    requires_hil_release: Literal[True] = Field(default=True,description='Separate human release is always required.')

    @model_validator(mode='after')
    def _consistency(self):
        opaque(self.policy_id);opaque(self.clause_id)
        if self.guardrail_passed:
            if self.rejection_reason is not None or self.projection is None or self.projection.is_incomplete_search or self.net_agentic_utility is None or self.expected_regulatory_cost is None or self.expected_liquidated_damages is None:
                raise ValueError('passing score requires complete projection and declared utility')
        elif self.rejection_reason is None:
            raise ValueError('nonpassing score requires a reason')
        if self.projection is not None and self.projection.clause_id!=self.clause_id:
            raise ValueError('projection clause mismatch')
        if self.projection is None:
            if self.contract_fulfillment_prob is not None:
                raise ValueError('unsolved result cannot assert probability')
        elif self.contract_fulfillment_prob is None or abs(self.contract_fulfillment_prob-self.projection.horizon_fulfilled)>self.projection.tolerance:
            raise ValueError('score probability disagrees with projection')
        if not self.guardrail_passed and self.net_agentic_utility is not None:
            raise ValueError('rejected or incomplete result cannot carry ranked utility')
        return self


class UtilityReceipt(_Frozen):
    assessment_digest: str = Field(pattern='^[0-9a-f]{64}$',description='Canonical complete scenario/policy/budget digest; measured elapsed time is excluded.')
    scores: tuple[AgenticUtilityScore,...] = Field(description='Every input policy, including incomplete/rejected candidates.')
    ranked_policy_ids: tuple[str,...] = Field(description='Complete passing policies only, sorted by descending monetary utility then opaque ID.')
    hold_recommended: bool = Field(description='Advisory escalation/hold recommendation only; no ledger mutation.')
    incomplete: bool = Field(description='Any horizon or compute incompletion, distinct from terminal blocked outcomes.')
    attempted: int = Field(ge=0,description='Count for which solver execution was attempted.')
    completed: int = Field(ge=0,description='Count of solver results returned within the whole-run budget.')
    elapsed_ms: float = Field(ge=0,allow_inf_nan=False,description='Measured whole-run evaluation duration, not a hard preemption guarantee.')
    persist_escalation: Literal[False] = Field(default=False,description='Evaluation does not persist a hold, outbox message or source mutation.')
    requires_hil_release: Literal[True] = Field(default=True,description='Human authority remains separate.')

    @model_validator(mode='after')
    def _consistency(self):
        if len({s.policy_id for s in self.scores})!=len(self.scores):
            raise ValueError('duplicate result identity')
        expected=tuple(s.policy_id for s in sorted((s for s in self.scores if s.guardrail_passed),key=lambda s:(-s.net_agentic_utility,s.policy_id)))
        if self.ranked_policy_ids!=expected:raise ValueError('ranking differs from complete passing scores')
        if self.completed>self.attempted or self.attempted>len(self.scores):raise ValueError('invalid work receipt')
        expected_incomplete=any(s.rejection_reason in ('horizon_exhausted','compute_budget_exhausted') for s in self.scores)
        if self.incomplete!=expected_incomplete:raise ValueError('incomplete flag differs from candidate outcomes')
        if self.completed!=sum(s.projection is not None for s in self.scores):raise ValueError('completed count differs from returned projections')
        if self.hold_recommended!=(not expected or self.incomplete):raise ValueError('hold recommendation inconsistent')
        return self


class EscalationProposal(_Frozen):
    proposal_id: str = Field(description='Opaque deterministic proposal/idempotency reference.')
    source_snapshot_digest: str = Field(pattern='^[0-9a-f]{64}$',description='Source snapshot whose recommendation may be reviewed.')
    expected_source_version: int = Field(ge=0,strict=True,description='Version that a future transactional staging adapter must compare.')
    reason: Literal['no_viable_candidate','incomplete_assessment'] = Field(description='Why human review is requested, not an actual hold or release event.')
    authorizes_execution: Literal[False] = Field(default=False,description='A proposal does not create a hold or execution authority.')


class HilStagingPort(Protocol):
    def stage(self,proposal: EscalationProposal,*,authority_ref: str,idempotency_key: str) -> str:
        """Reserved future transaction boundary; no implementation or route invokes this in this slice."""
        ...
