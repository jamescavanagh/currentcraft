"""Versioned, array-free shared contract; deterministic pure-Python reference solver."""
from __future__ import annotations
from dataclasses import asdict, fields, is_dataclass
from math import isfinite, fsum
from time import monotonic
from typing import Literal, Protocol
import hashlib
import json
from typing import get_type_hints, get_origin, get_args

from pydantic import Field, model_validator
from app.application.common.contracts import _Frozen
from app.domain.contract.markov_path import (MarkovChain, MarkovValidationError,
    SimulationBudgetExceeded, check_absorbing_reachability)
from app.domain.contract.requirements import opaque

SCHEMA_VERSION='contract-markov/v1'


def reject_unknown_domain_fields(value, cls):
    """Application-side strict decoding without adding Pydantic to domain dataclasses."""
    if not isinstance(value,dict) or not is_dataclass(cls):
        return
    known={f.name for f in fields(cls)}
    if set(value)-known:
        raise ValueError('unknown domain field in application payload')
    hints=get_type_hints(cls)
    for name,raw in value.items():
        annotation=hints.get(name)
        if is_dataclass(annotation):
            reject_unknown_domain_fields(raw,annotation)
        elif get_origin(annotation) is tuple and isinstance(raw,(list,tuple)):
            element=get_args(annotation)[0]
            if is_dataclass(element):
                for item in raw:reject_unknown_domain_fields(item,element)


class PathFulfillmentProjection(_Frozen):
    schema_version: Literal['contract-markov/v1'] = Field(default=SCHEMA_VERSION,description='Versioned evaluation boundary shared by all three PRs.')
    clause_id: str = Field(description='Opaque clause identity, not a legal certification.')
    model_digest: str = Field(pattern='^[0-9a-f]{64}$',description='Digest of the exact declared transition model and revision.')
    model_id: str = Field(description='Opaque synthetic model identity.')
    model_revision: str = Field(description='Exact modeled revision.')
    modeled_state_ids: tuple[str,...] = Field(description='Canonical transient state vocabulary, not an asserted realized execution path.')
    evidence_floor_edge_ids: tuple[str,...] = Field(default=(),description='All known minimum-evidence edges; not proof of a critical path or process bottleneck.')
    min_evidence_score: float | None = Field(default=None,ge=0,le=1,allow_inf_nan=False,description='Model-wide minimum edge evidence, not transition probability or enumerated path score; None means unknown.')
    prob_contract_fulfilled: float = Field(ge=0,le=1,allow_inf_nan=False,description='Eventual modeled fulfilled absorption probability, not observed actual fulfillment.')
    prob_contract_blocked: float = Field(ge=0,le=1,allow_inf_nan=False,description='Eventual terminal blocked probability for this model, not legal breach or exhaustive search proof.')
    expected_epochs_to_absorption: float = Field(ge=0,allow_inf_nan=False,description='Expected eventual absorption time from the declared start state.')
    horizon_fulfilled: float = Field(ge=0,le=1,allow_inf_nan=False,description='Mass absorbed into fulfilled by the finite requested horizon.')
    horizon_blocked: float = Field(ge=0,le=1,allow_inf_nan=False,description='Mass absorbed into blocked by the finite requested horizon.')
    unresolved_probability_mass: float = Field(ge=0,le=1,allow_inf_nan=False,description='Mass remaining transient at the finite horizon; never reassigned to blocked.')
    blocked_occupancy_by_epoch: tuple[float,...] = Field(description='Cumulative blocked mass after each epoch for explicit synthetic damage accounting.')
    horizon_epochs: int = Field(ge=1,le=120,description='Actual finite rollout horizon; no silent truncation.')
    is_incomplete_search: bool = Field(description='True when finite horizon leaves unresolved mass above the declared threshold.')
    method: Literal['python-pivoted-solve','numpy-solve'] = Field(description='Executed numerical method, not an inferred runtime claim.')
    residual: float = Field(ge=0,allow_inf_nan=False,description='Measured maximum linear-system residual.')
    tolerance: float = Field(default=1e-9,gt=0,allow_inf_nan=False,description='Absolute stochastic and residual tolerance.')
    authorizes_execution: Literal[False] = Field(default=False,description='Simulation never authorizes execution.')
    requires_hil_release: Literal[True] = Field(default=True,description='Consequences require separate accountable human release.')

    @model_validator(mode='after')
    def _consistent(self):
        for ident in (self.clause_id,self.model_id,self.model_revision,*self.modeled_state_ids,*self.evidence_floor_edge_ids):opaque(ident)
        if abs(self.prob_contract_fulfilled+self.prob_contract_blocked-1)>self.tolerance:raise ValueError('eventual mass not normalized')
        if abs(self.horizon_fulfilled+self.horizon_blocked+self.unresolved_probability_mass-1)>self.tolerance:raise ValueError('finite-horizon mass not conserved')
        b=self.blocked_occupancy_by_epoch
        if len(b)!=self.horizon_epochs or any(not isfinite(v) or not 0<=v<=1 for v in b):raise ValueError('invalid epoch occupancy')
        if any(y+self.tolerance<x for x,y in zip(b,b[1:])) or abs(b[-1]-self.horizon_blocked)>self.tolerance:raise ValueError('blocked occupancy inconsistent')
        if self.horizon_fulfilled>self.prob_contract_fulfilled+self.tolerance or self.horizon_blocked>self.prob_contract_blocked+self.tolerance:raise ValueError('finite absorption exceeds eventual')
        if self.is_incomplete_search!=(self.unresolved_probability_mass>self.tolerance):raise ValueError('incomplete flag disagrees with unresolved mass')
        if self.residual>self.tolerance:raise ValueError('linear solve residual too high')
        return self


def model_digest(chain: MarkovChain) -> str:
    obj=asdict(chain);obj['transient_states']=sorted(chain.transient_states)
    obj['edges']=sorted(obj['edges'],key=lambda e:e['edge_id'])
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def check_deadline(deadline: float | None):
    if deadline is not None and monotonic()>=deadline:raise SimulationBudgetExceeded('compute budget exhausted')


def system(chain: MarkovChain):
    check_absorbing_reachability(chain)
    states=tuple(sorted(chain.transient_states));pos={s:i for i,s in enumerate(states)};n=len(states)
    q=[[0.0]*n for _ in range(n)];r=[[0.0,0.0] for _ in range(n)]
    for e in sorted(chain.edges,key=lambda e:e.edge_id):
        i=pos[e.from_state]
        if e.to_state in pos:q[i][pos[e.to_state]]+=e.probability
        else:r[i][0 if e.to_state=='FULFILLED' else 1]+=e.probability
    return q,r,pos[chain.start_state]


def rollout(q,r,start,horizon,deadline=None):
    n=len(q);mass=[0.0]*n;mass[start]=1.0;success=blocked=0.0;occupancy=[]
    for _ in range(horizon):
        check_deadline(deadline)
        success+=fsum(mass[i]*r[i][0] for i in range(n))
        blocked+=fsum(mass[i]*r[i][1] for i in range(n))
        mass=[fsum(mass[i]*q[i][j] for i in range(n)) for j in range(n)]
        occupancy.append(min(1.0,max(0.0,blocked)))
    return success,blocked,fsum(mass),tuple(occupancy)


def projection(chain,clause_id,horizon,q,r,start,solution,residual,method,deadline=None):
    success,blocked,unknown,occ=rollout(q,r,start,horizon,deadline)
    clip=lambda x:min(1.0,max(0.0,float(x)))
    return PathFulfillmentProjection(clause_id=clause_id,model_digest=model_digest(chain),model_id=chain.model_id,
        model_revision=chain.model_revision,modeled_state_ids=tuple(sorted(chain.transient_states)),
        evidence_floor_edge_ids=tuple(sorted(e.edge_id for e in chain.edges
            if chain.min_evidence_score is not None and e.evidence_score==chain.min_evidence_score)),
        min_evidence_score=chain.min_evidence_score,
        prob_contract_fulfilled=clip(solution[start][0]),prob_contract_blocked=clip(solution[start][1]),
        expected_epochs_to_absorption=solution[start][2],horizon_fulfilled=clip(success),horizon_blocked=clip(blocked),
        unresolved_probability_mass=clip(unknown),blocked_occupancy_by_epoch=occ,horizon_epochs=horizon,
        is_incomplete_search=unknown>1e-9,method=method,residual=residual)


class MarkovSolverPort(Protocol):
    def solve(self,chain: MarkovChain,clause_id: str,horizon: int=12,deadline: float | None=None) -> PathFulfillmentProjection: ...


class ReferenceMarkovSolver:
    """Pivoted Gauss-Jordan reference. No arrays, I/O, framework or infrastructure imports."""
    def solve(self,chain,clause_id,horizon=12,deadline=None):
        if type(horizon) is not int or not 1<=horizon<=120:raise MarkovValidationError('invalid horizon')
        check_deadline(deadline);q,r,start=system(chain);n=len(q)
        a=[[float(i==j)-q[i][j] for j in range(n)] for i in range(n)]
        rhs=[row+[1.0] for row in r];work=[a[i][:]+rhs[i][:] for i in range(n)]
        for j in range(n):
            check_deadline(deadline)
            pivot=max(range(j,n),key=lambda i:abs(work[i][j]))
            if abs(work[pivot][j])<1e-12:raise MarkovValidationError('singular or ill-conditioned transient system')
            work[j],work[pivot]=work[pivot],work[j]
            d=work[j][j];work[j]=[v/d for v in work[j]]
            for i in range(n):
                if i==j:continue
                scale=work[i][j];work[i]=[x-scale*y for x,y in zip(work[i],work[j])]
        solution=[row[n:] for row in work]
        if any(not isfinite(v) for row in solution for v in row):raise MarkovValidationError('nonfinite solve result')
        residual=max(abs(fsum(a[i][j]*solution[j][k] for j in range(n))-rhs[i][k]) for i in range(n) for k in range(3))
        if residual>1e-9 or any(row[2]<0 or any(v < -1e-9 or v>1+1e-9 for v in row[:2]) for row in solution):raise MarkovValidationError('invalid solve result')
        return projection(chain,clause_id,horizon,q,r,start,solution,residual,'python-pivoted-solve',deadline)
