import ast
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from time import monotonic
import unittest
from pydantic import ValidationError
from app.domain.contract.requirements import *
from app.domain.contract.markov_path import *
from app.application.simulation.markov_evaluator import ReferenceMarkovSolver,model_digest


def chain(loop=0.0,success=1.0,evidence=0.8):
    edges=[MarkovTransitionEdge('s-0','FULFILLED',(1-loop)*success,evidence,'e-f'),
           MarkovTransitionEdge('s-0','BLOCKED',(1-loop)*(1-success),evidence,'e-b')]
    if loop:edges.append(MarkovTransitionEdge('s-0','s-0',loop,evidence,'e-loop'))
    return MarkovChain('model-0','v-1',('s-0',),'s-0',tuple(edges))


class ContractMarkovTests(unittest.TestCase):
    def setUp(self):self.solver=ReferenceMarkovSolver()
    def test_absorption_hand_computed(self):
        p=self.solver.solve(chain(success=.75),'clause-0',1)
        self.assertAlmostEqual(p.prob_contract_fulfilled,.75);self.assertAlmostEqual(p.prob_contract_blocked,.25)
        self.assertEqual(p.expected_epochs_to_absorption,1);self.assertFalse(p.is_incomplete_search)
    def test_geometric_chain_hand_computed(self):
        p=self.solver.solve(chain(loop=.5,success=.8),'clause-0',2)
        self.assertAlmostEqual(p.prob_contract_fulfilled,.8);self.assertAlmostEqual(p.expected_epochs_to_absorption,2)
        self.assertAlmostEqual(p.horizon_fulfilled,.6);self.assertAlmostEqual(p.horizon_blocked,.15)
        self.assertAlmostEqual(p.unresolved_probability_mass,.25);self.assertTrue(p.is_incomplete_search)
    def test_completed_blocked_not_incomplete(self):
        p=self.solver.solve(chain(success=0),'clause-0',1)
        self.assertEqual(p.prob_contract_blocked,1);self.assertFalse(p.is_incomplete_search)
    def test_incomplete_not_blocked(self):
        p=self.solver.solve(chain(loop=.9),'clause-0',1)
        self.assertEqual(p.horizon_blocked,0);self.assertAlmostEqual(p.unresolved_probability_mass,.9)
    def test_evidence_does_not_scale_probability(self):
        a=self.solver.solve(chain(success=.7,evidence=.1),'clause-0')
        b=self.solver.solve(chain(success=.7,evidence=.9),'clause-0')
        self.assertEqual(a.prob_contract_fulfilled,b.prob_contract_fulfilled)
        self.assertNotEqual(a.min_evidence_score,b.min_evidence_score)
    def test_unknown_evidence_not_zero(self):
        self.assertIsNone(self.solver.solve(chain(evidence=None),'clause-0').min_evidence_score)
    def test_closed_class_rejected(self):
        with self.assertRaises(MarkovValidationError):self.solver.solve(chain(loop=1),'clause-0')
    def test_two_state_closed_class_rejected(self):
        c=MarkovChain('m','v',('a','b'),'a',(MarkovTransitionEdge('a','b',1,.8,'e-a'),MarkovTransitionEdge('b','a',1,.8,'e-b')))
        with self.assertRaises(MarkovValidationError):self.solver.solve(c,'c')
    def test_two_state_chain(self):
        c=MarkovChain('m','v',('a','b'),'a',(MarkovTransitionEdge('a','b',1,.8,'e-a'),MarkovTransitionEdge('b','FULFILLED',1,.8,'e-b')))
        p=self.solver.solve(c,'c',1);self.assertEqual(p.expected_epochs_to_absorption,2);self.assertEqual(p.unresolved_probability_mass,1)
        p=self.solver.solve(c,'c',2);self.assertEqual(p.horizon_fulfilled,1)
    def test_and_requirements_not_one_path(self):
        g=RequirementGraph((RequirementNode('a',RequirementState.FULFILLED),RequirementNode('b',RequirementState.EVIDENCE_PENDING)))
        self.assertFalse(g.mandatory_satisfied())
        self.assertTrue(replace(g,nodes=(g.nodes[0],replace(g.nodes[1],state=RequirementState.FULFILLED))).mandatory_satisfied())
    def test_empty_requirements_not_permission(self):self.assertFalse(RequirementGraph(()).mandatory_satisfied())
    def test_optional_requirement_not_mandatory(self):
        self.assertTrue(RequirementGraph((RequirementNode('a',RequirementState.FULFILLED),RequirementNode('b',RequirementState.BLOCKED,False))).mandatory_satisfied())
    def test_requires_link_promotes_required_dependency(self):
        g=RequirementGraph((RequirementNode('a',RequirementState.FULFILLED),RequirementNode('b',RequirementState.BLOCKED,False)),
            (RequirementLink('e','a','b',DependencyType.REQUIRES),))
        self.assertFalse(g.mandatory_satisfied())
    def test_duplicate_graph_id_rejected(self):
        with self.assertRaises(ValueError):RequirementGraph((RequirementNode('a',RequirementState.FULFILLED),)*2)
    def test_unmapped_graph_link_rejected(self):
        with self.assertRaises(ValueError):RequirementGraph((RequirementNode('a',RequirementState.FULFILLED),),(RequirementLink('e','a','b',DependencyType.REQUIRES),))
    def test_clause_never_authorizes(self):
        with self.assertRaises(ValueError):CommercialContractClause('c','ct','d',.8,Decimal(10),Decimal(1),authorizes_execution=True)
    def test_invalid_money_and_floor(self):
        for val in (Decimal('NaN'),Decimal('-1')):
            with self.assertRaises(ValueError):CommercialContractClause('c','ct','d',.8,val,Decimal(1))
        for v in (float('nan'),0,1.1):
            with self.assertRaises(ValueError):CommercialContractClause('c','ct','d',v,Decimal(1),Decimal(1))
    def test_invalid_probability(self):
        for p in (float('nan'),float('inf'),-.1,1.1,None,True):
            with self.assertRaises(ValueError):MarkovTransitionEdge('a','FULFILLED',p,.5,'e')
    def test_row_sum_rejected(self):
        with self.assertRaises(MarkovValidationError):MarkovChain('m','v',('a',),'a',(MarkovTransitionEdge('a','FULFILLED',.8,.5,'e'),))
    def test_duplicate_edge_rejected(self):
        e=MarkovTransitionEdge('a','FULFILLED',.5,.5,'e')
        with self.assertRaises(MarkovValidationError):MarkovChain('m','v',('a',),'a',(e,e))
    def test_unmapped_transition_rejected(self):
        with self.assertRaises(MarkovValidationError):MarkovChain('m','v',('a',),'a',(MarkovTransitionEdge('a','missing',1,.5,'e'),))
    def test_model_digest_order_invariant(self):
        c=chain(.5,.8)
        self.assertEqual(model_digest(c),model_digest(replace(c,edges=c.edges[::-1])))
    def test_deadline_typed(self):
        with self.assertRaises(SimulationBudgetExceeded):self.solver.solve(chain(),'c',deadline=monotonic()-1)
    def test_bad_horizon_rejected(self):
        for h in (0,121,True):
            with self.assertRaises(MarkovValidationError):self.solver.solve(chain(),'c',h)
    def test_projection_flags_not_mutable(self):
        p=self.solver.solve(chain(),'c')
        with self.assertRaises(ValidationError):type(p).model_validate({**p.model_dump(),'authorizes_execution':True})
    def test_domain_and_application_layering(self):
        root=Path(__file__).resolve().parents[1]
        for p in (root/'src/app/domain/contract').glob('*.py'):
            for n in ast.walk(ast.parse(p.read_text())):
                names=[a.name for a in n.names] if isinstance(n,ast.Import) else [n.module or ''] if isinstance(n,ast.ImportFrom) else []
                self.assertFalse(any(x.startswith(('numpy','torch','fastapi','pydantic','app.application','app.infrastructure','app.interfaces')) for x in names),p)
        p=root/'src/app/application/simulation/markov_evaluator.py'
        for n in ast.walk(ast.parse(p.read_text())):
            names=[a.name for a in n.names] if isinstance(n,ast.Import) else [n.module or ''] if isinstance(n,ast.ImportFrom) else []
            self.assertFalse(any(x.startswith(('numpy','torch','fastapi','app.infrastructure','app.interfaces')) for x in names),p)
