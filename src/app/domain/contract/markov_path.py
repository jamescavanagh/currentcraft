"""Declared synthetic probability model. Evidence never changes transition mass."""
from __future__ import annotations
from dataclasses import dataclass
from math import isfinite, fsum
from .requirements import opaque

TERMINALS=('FULFILLED','BLOCKED')


class MarkovValidationError(ValueError):
    """Invalid declared model, including nonabsorbing or ill-conditioned transient dynamics."""


class SimulationBudgetExceeded(RuntimeError):
    """A cooperative computational boundary was reached; not a modeled blocked outcome."""


@dataclass(frozen=True)
class MarkovTransitionEdge:
    from_state: str
    to_state: str
    probability: float
    evidence_score: float | None
    edge_id: str

    def __post_init__(self):
        opaque(self.from_state)
        if self.to_state not in TERMINALS:opaque(self.to_state)
        opaque(self.edge_id)
        values=(self.probability,) if self.evidence_score is None else (self.probability,self.evidence_score)
        for value in values:
            if type(value) not in (int,float) or not isfinite(value) or not 0<=value<=1:
                raise MarkovValidationError('probabilities/evidence must be finite in [0,1]')


@dataclass(frozen=True)
class MarkovChain:
    model_id: str
    model_revision: str
    transient_states: tuple[str,...]
    start_state: str
    edges: tuple[MarkovTransitionEdge,...]
    epoch_unit: str = 'synthetic-epoch'
    basis: str = 'synthetic'

    def __post_init__(self):
        opaque(self.model_id);opaque(self.model_revision);opaque(self.epoch_unit)
        if self.basis!='synthetic':raise MarkovValidationError('synthetic model basis required')
        if not isinstance(self.transient_states,tuple) or not isinstance(self.edges,tuple):raise MarkovValidationError('immutable tuples required')
        if not 1<=len(self.transient_states)<=64 or len(set(self.transient_states))!=len(self.transient_states):raise MarkovValidationError('invalid transient state set')
        if not 1<=len(self.edges)<=4096 or len({e.edge_id for e in self.edges})!=len(self.edges):raise MarkovValidationError('invalid edge identity/count')
        for state in self.transient_states:opaque(state)
        states=set(self.transient_states)
        if self.start_state not in states:raise MarkovValidationError('start state is unmapped')
        for e in self.edges:
            if e.from_state not in states or e.to_state not in states|set(TERMINALS):raise MarkovValidationError('unmapped transition state')
        for state in states:
            if abs(fsum(e.probability for e in self.edges if e.from_state==state)-1)>1e-9:
                raise MarkovValidationError('transition rows must sum to one')

    @property
    def min_evidence_score(self):
        # All specified paths are not enumerated here: this is a model-wide edge floor.
        if any(e.evidence_score is None for e in self.edges):return None
        return min(e.evidence_score for e in self.edges)


def check_absorbing_reachability(chain: MarkovChain) -> None:
    """Every transient class must be able to reach some terminal on a positive-probability path."""
    reached=set(TERMINALS)
    for _ in chain.transient_states:
        reached.update(e.from_state for e in chain.edges if e.probability>0 and e.to_state in reached)
    if not set(chain.transient_states)<=reached:raise MarkovValidationError('nonabsorbing transient class')
