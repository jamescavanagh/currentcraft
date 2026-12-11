"""Pure application evaluation; never calls a ledger, outbox, staging port or ERP."""
from decimal import Decimal, localcontext
from time import monotonic
import hashlib
import json
from pydantic import TypeAdapter
from app.domain.contract.markov_path import MarkovValidationError,SimulationBudgetExceeded
from .utility_contracts import AgenticUtilityScore,UtilityReceipt,ClauseScenario,CandidateActionPolicy,SimulationBudget


class AgenticUtilityEvaluator:
    def __init__(self,solver):self.solver=solver

    def evaluate(self,scenarios,policies,budget):
        start=monotonic()
        # Do not trust model_copy/model_construct or a caller's mutable collections.
        # The HTTP DTO is not the only possible caller of this application boundary.
        budget=SimulationBudget.model_validate(budget.model_dump(warnings=False))
        if len(policies)>budget.max_candidate_branches:raise ValueError('candidate budget exceeded; request rejected without truncation')
        if len(scenarios)>32:raise ValueError('clause budget exceeded')
        scenarios=tuple(ClauseScenario.model_validate(s.model_dump(warnings=False)) for s in scenarios)
        policies=tuple(CandidateActionPolicy.model_validate(p.model_dump(warnings=False)) for p in policies)
        if len({p.policy_id for p in policies})!=len(policies):raise ValueError('duplicate policy identity')
        if len({s.clause.clause_id for s in scenarios})!=len(scenarios):raise ValueError('duplicate clause identity')
        # Canonical inputs must share an evaluation order under the same deadline.
        policies=tuple(sorted(policies,key=lambda p:p.policy_id))
        deadline=start+budget.max_wall_clock_ms/1000
        data={'scenarios':TypeAdapter(tuple[ClauseScenario,...]).dump_python(tuple(sorted(scenarios,key=lambda s:s.clause.clause_id)),mode='json'),
              'policies':[p.model_dump(mode='json') for p in policies],
              'budget':budget.model_dump(mode='json')}
        assessment_digest=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        by_id={s.clause.clause_id:s for s in scenarios};scores=[];attempted=completed=0
        for p in policies:
            reason=None;projection=None;reg=damages=utility=None
            scenario=by_id.get(p.clause_id)
            if monotonic()>=deadline:reason='compute_budget_exhausted'
            elif scenario is None:reason='scope_mismatch'
            elif not p.has_verified_evidence or not p.evidence_refs:reason='unverified_evidence'
            elif not scenario.requirements.mandatory_satisfied():reason='prerequisites_unmet'
            elif p.currency!=scenario.clause.currency or p.baseline_revision!=scenario.baseline.model_revision or p.chain.model_id!=scenario.baseline.model_id or set(p.chain.transient_states)!=set(scenario.baseline.transient_states) or p.chain.start_state!=scenario.baseline.start_state or p.chain.epoch_unit!=scenario.baseline.epoch_unit or len(p.epoch_costs)!=budget.max_horizon_epochs:reason='scope_mismatch'
            elif scenario.committed_cost+max(p.estimated_cost_delta,Decimal(0))>scenario.clause.allocated_budget:reason='budget_exceeded'
            elif monotonic()>=deadline:reason='compute_budget_exhausted'
            else:
                attempted+=1
                try:
                    projection=self.solver.solve(p.chain,p.clause_id,budget.max_horizon_epochs,deadline)
                    if monotonic()>=deadline:raise SimulationBudgetExceeded('late solve')
                    completed+=1
                    if projection.is_incomplete_search:reason='horizon_exhausted'
                    elif projection.horizon_fulfilled<scenario.clause.required_fulfillment_floor:reason='below_target'
                    else:
                        with localcontext() as ctx:
                            ctx.prec=34
                            g=budget.discount_factor_gamma
                            reg=sum((g**t*c for t,c in enumerate(p.epoch_costs)),Decimal(0))
                            damages=sum((g**(t+1)*scenario.clause.liquidated_damages_per_epoch*Decimal(str(v)) for t,v in enumerate(projection.blocked_occupancy_by_epoch)),Decimal(0)) if scenario.damages_enabled else Decimal(0)
                            utility=scenario.success_value*Decimal(str(projection.horizon_fulfilled))-p.estimated_cost_delta-reg-damages
                except SimulationBudgetExceeded:reason='compute_budget_exhausted';projection=None
                except ValueError:reason='invalid_model'
            scores.append(AgenticUtilityScore(policy_id=p.policy_id,clause_id=p.clause_id,
                expected_regulatory_cost=reg,expected_liquidated_damages=damages,net_agentic_utility=utility,
                contract_fulfillment_prob=projection.horizon_fulfilled if projection is not None else None,
                guardrail_passed=reason is None,rejection_reason=reason,projection=projection))
        ranked=tuple(s.policy_id for s in sorted((s for s in scores if s.guardrail_passed),key=lambda s:(-s.net_agentic_utility,s.policy_id)))
        incomplete=any(s.rejection_reason in ('compute_budget_exhausted','horizon_exhausted') for s in scores)
        return UtilityReceipt(assessment_digest=assessment_digest,scores=tuple(scores),ranked_policy_ids=ranked,hold_recommended=not ranked or incomplete,
            incomplete=incomplete,attempted=attempted,completed=completed,elapsed_ms=(monotonic()-start)*1000)
