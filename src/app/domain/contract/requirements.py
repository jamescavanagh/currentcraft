"""Contract targets are evaluation inputs, never execution authority."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from math import isfinite
import re


def opaque(value: str) -> str:
    if not isinstance(value,str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,95}',value):
        raise ValueError('invalid opaque identity')
    return value


def money(value: Decimal) -> Decimal:
    if not isinstance(value,Decimal) or not value.is_finite() or value < 0:
        raise ValueError('money must be finite nonnegative Decimal')
    return value


class RequirementState(str,Enum):
    UNSTARTED='UNSTARTED'
    IN_PROGRESS='IN_PROGRESS'
    EVIDENCE_PENDING='EVIDENCE_PENDING'
    FULFILLED='FULFILLED'
    BLOCKED='BLOCKED'


class DependencyType(str,Enum):
    REQUIRES='REQUIRES'
    SUPPLIED_BY='SUPPLIED_BY'
    ALLOCATED_TO='ALLOCATED_TO'
    PREDECESSOR_OF='PREDECESSOR_OF'
    SUBSTITUTES_FOR='SUBSTITUTES_FOR'


@dataclass(frozen=True)
class CommercialContractClause:
    clause_id: str
    contract_id: str
    deliverable_node_id: str
    required_fulfillment_floor: float
    allocated_budget: Decimal
    liquidated_damages_per_epoch: Decimal
    currency: str = 'USD'
    authorizes_execution: bool = False

    def __post_init__(self):
        for value in (self.clause_id,self.contract_id,self.deliverable_node_id):opaque(value)
        if self.authorizes_execution is not False:
            raise ValueError('clauses never authorize execution')
        if not isinstance(self.required_fulfillment_floor,(int,float)) or isinstance(self.required_fulfillment_floor,bool) or not isfinite(self.required_fulfillment_floor) or not 0 < self.required_fulfillment_floor <= 1:
            raise ValueError('fulfillment target must be finite in (0,1]')
        money(self.allocated_budget);money(self.liquidated_damages_per_epoch)
        if not re.fullmatch('[A-Z]{3}',self.currency):raise ValueError('currency must be explicit ISO-style three-letter code')


@dataclass(frozen=True)
class RequirementNode:
    node_id: str
    state: RequirementState
    mandatory: bool = True

    def __post_init__(self):
        opaque(self.node_id)
        if not isinstance(self.state,RequirementState):raise ValueError('typed requirement state required')
        if type(self.mandatory) is not bool:raise ValueError('mandatory must be bool')


@dataclass(frozen=True)
class RequirementLink:
    edge_id: str
    source_id: str
    destination_id: str
    relation: DependencyType

    def __post_init__(self):
        for x in (self.edge_id,self.source_id,self.destination_id):opaque(x)
        if not isinstance(self.relation,DependencyType):raise ValueError('typed dependency required')


@dataclass(frozen=True)
class RequirementGraph:
    nodes: tuple[RequirementNode,...]
    links: tuple[RequirementLink,...] = ()

    def __post_init__(self):
        if not isinstance(self.nodes,tuple) or not isinstance(self.links,tuple):raise ValueError('immutable tuples required')
        if len({n.node_id for n in self.nodes}) != len(self.nodes):raise ValueError('duplicate node identity')
        if len({e.edge_id for e in self.links}) != len(self.links):raise ValueError('duplicate edge identity')
        ids={n.node_id for n in self.nodes}
        if any(e.source_id not in ids or e.destination_id not in ids for e in self.links):raise ValueError('unmapped requirement endpoint')

    def mandatory_satisfied(self) -> bool:
        required_ids={n.node_id for n in self.nodes if n.mandatory}
        for _ in self.nodes:
            required_ids.update(e.destination_id for e in self.links
                                if e.relation is DependencyType.REQUIRES and e.source_id in required_ids)
        required=tuple(n for n in self.nodes if n.node_id in required_ids)
        # An empty requirement basis is undefined, not vacuous permission.
        return bool(required) and all(n.state is RequirementState.FULFILLED for n in required)
