import ast
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from time import monotonic
import unittest
from unittest.mock import patch
import numpy as np
from pydantic import ValidationError
from app.domain.contract.requirements import *
from app.domain.contract.markov_path import *
from app.application.simulation.markov_evaluator import ReferenceMarkovSolver
from app.application.simulation.utility_contracts import *
from app.application.simulation.agentic_evaluator import AgenticUtilityEvaluator
from app.infrastructure.simulation.numpy_markov_solver import NumpyMarkovSolver


def kernel(loop=0.0,success=1.0,evidence=.8):
    es=[MarkovTransitionEdge('s','FULFILLED',(1-loop)*success,evidence,'e-f'),MarkovTransitionEdge('s','BLOCKED',(1-loop)*(1-success),evidence,'e-b')]
    if loop:es.append(MarkovTransitionEdge('s','s',loop,evidence,'e-loop'))
    return MarkovChain('m','v-1',('s',),'s',tuple(es))


def scenario(**kw):
    d=dict(clause=CommercialContractClause('clause-0','contract-0','deliverable-0',.5,D(100),D(10)),
        requirements=RequirementGraph((RequirementNode('pre-0',RequirementState.FULFILLED),)),baseline=kernel(),success_value=D(200))
    d.update(kw);return ClauseScenario(**d)


def policy(**kw):
    d=dict(policy_id='policy-0',clause_id='clause-0',baseline_revision='v-1',action_type='SYNTHETIC',
        estimated_cost_delta=D(5),currency='USD',has_verified_evidence=True,evidence_refs=('evidence-0',),chain=kernel(),epoch_costs=(D(2),D(4)))
    d.update(kw);return CandidateActionPolicy(**d)


class UtilityTests(unittest.TestCase):
    def setUp(self):
        self.solver=NumpyMarkovSolver();self.eval=AgenticUtilityEvaluator(self.solver)
        self.budget=SimulationBudget(max_horizon_epochs=2,discount_factor_gamma=D('.5'),max_wall_clock_ms=5000)
    def run_one(self,p=None,s=None,b=None):return self.eval.evaluate((s or scenario(),),(p or policy(),),b or self.budget)
    def test_declared_money_equation(self):
        r=self.run_one();s=r.scores[0]
        self.assertEqual(s.expected_regulatory_cost,D(4));self.assertEqual(s.net_agentic_utility,D(191))
        self.assertEqual(r.ranked_policy_ids,('policy-0',));self.assertFalse(r.hold_recommended)
    def test_damages_explicit_blocked_occupancy(self):
        r=self.run_one(policy(chain=kernel(success=.5)),scenario(damages_enabled=True))
        # Epoch costs 4; success utility 100; damages .5*10*(.5+.25)=3.75; delta 5.
        self.assertEqual(r.scores[0].expected_liquidated_damages,D('3.75'))
        self.assertEqual(r.scores[0].net_agentic_utility,D('87.25'))
    def test_no_damages_unless_enabled(self):
        self.assertEqual(self.run_one(policy(chain=kernel(success=.5))).scores[0].expected_liquidated_damages,D(0))
    def test_unverified_rejected(self):
        r=self.run_one(policy(has_verified_evidence=False));self.assertEqual(r.scores[0].rejection_reason,'unverified_evidence');self.assertEqual(r.attempted,0)
    def test_verification_boolean_alone_insufficient(self):
        self.assertFalse(self.run_one(policy(evidence_refs=())).scores[0].guardrail_passed)
    def test_committed_budget_not_just_delta(self):
        r=self.run_one(s=scenario(committed_cost=D(98)));self.assertEqual(r.scores[0].rejection_reason,'budget_exceeded')
    def test_negative_delta_not_authority(self):
        r=self.run_one(policy(estimated_cost_delta=D(-5)));self.assertFalse(r.scores[0].authorizes_execution)
    def test_prerequisite_and_guard(self):
        req=RequirementGraph((RequirementNode('p-a',RequirementState.FULFILLED),RequirementNode('p-b',RequirementState.EVIDENCE_PENDING)))
        self.assertEqual(self.run_one(s=scenario(requirements=req)).scores[0].rejection_reason,'prerequisites_unmet')
    def test_unknown_clause(self):
        self.assertEqual(self.run_one(policy(clause_id='other')).scores[0].rejection_reason,'scope_mismatch')
    def test_currency_mismatch(self):self.assertEqual(self.run_one(policy(currency='EUR')).scores[0].rejection_reason,'scope_mismatch')
    def test_revision_mismatch(self):self.assertEqual(self.run_one(policy(baseline_revision='v-2')).scores[0].rejection_reason,'scope_mismatch')
    def test_cost_horizon_mismatch(self):self.assertEqual(self.run_one(policy(epoch_costs=(D(1),))).scores[0].rejection_reason,'scope_mismatch')
    def test_horizon_incomplete_not_ranked(self):
        r=self.run_one(policy(chain=kernel(loop=.5)));self.assertTrue(r.incomplete);self.assertFalse(r.ranked_policy_ids)
        self.assertEqual(r.scores[0].rejection_reason,'horizon_exhausted');self.assertTrue(r.hold_recommended)
        self.assertGreater(r.scores[0].projection.unresolved_probability_mass,0)
    def test_nonabsorbing_typed_rejection(self):
        r=self.run_one(policy(chain=kernel(loop=1)));self.assertEqual(r.scores[0].rejection_reason,'invalid_model')
        self.assertIsNone(r.scores[0].contract_fulfillment_prob)
    def test_below_target_not_ranked(self):
        r=self.run_one(policy(chain=kernel(success=.1)));self.assertEqual(r.scores[0].rejection_reason,'below_target')
    def test_empty_candidates_recommend_only(self):
        r=self.eval.evaluate((scenario(),),(),self.budget);self.assertTrue(r.hold_recommended);self.assertFalse(r.persist_escalation)
    def test_count_limit_no_truncation(self):
        with self.assertRaises(ValueError):self.eval.evaluate((scenario(),),(policy(),policy(policy_id='p-2')),SimulationBudget(max_candidate_branches=1))
    def test_duplicate_policy_rejected(self):
        with self.assertRaises(ValueError):self.eval.evaluate((scenario(),),(policy(),policy()),self.budget)
    def test_ranking_and_tie_break(self):
        r=self.eval.evaluate((scenario(),),(policy(policy_id='p-z'),policy(policy_id='p-a')),self.budget)
        self.assertEqual(r.ranked_policy_ids,('p-a','p-z'))
    def test_all_inputs_preserved(self):
        r=self.eval.evaluate((scenario(),),(policy(),policy(policy_id='p-b',has_verified_evidence=False)),self.budget)
        self.assertEqual(len(r.scores),2);self.assertEqual(r.ranked_policy_ids,('policy-0',))
    def test_deadline_stops_uninterruptible_late_result(self):
        # Validate actual port boundary with a measured late return; no claim of thread cancellation.
        class Late:
            def solve(inner,*args):
                import time
                time.sleep(.020)
                return ReferenceMarkovSolver().solve(args[0],args[1],args[2])
        r=AgenticUtilityEvaluator(Late()).evaluate((scenario(),),(policy(),),SimulationBudget(max_horizon_epochs=2,max_wall_clock_ms=10))
        self.assertEqual(r.scores[0].rejection_reason,'compute_budget_exhausted');self.assertTrue(r.incomplete)
    def test_numpy_reference_parity(self):
        ref=ReferenceMarkovSolver()
        for loop in (0,.2,.5,.9):
            for success in (0,.3,.8,1):
                for horizon in (1,5,20):
                    a=ref.solve(kernel(loop,success),'c',horizon);b=self.solver.solve(kernel(loop,success),'c',horizon)
                    for f in ('prob_contract_fulfilled','prob_contract_blocked','expected_epochs_to_absorption','horizon_fulfilled','horizon_blocked','unresolved_probability_mass'):
                        self.assertAlmostEqual(getattr(a,f),getattr(b,f),places=10)
    def test_numpy_nonabsorbing_error(self):
        with self.assertRaises(MarkovValidationError):self.solver.solve(kernel(loop=1),'c')
    def test_numpy_expired_deadline(self):
        with self.assertRaises(SimulationBudgetExceeded):self.solver.solve(kernel(),'c',deadline=monotonic()-1)
    def test_evidence_does_not_change_numpy_absorption(self):
        self.assertEqual(self.solver.solve(kernel(evidence=.1),'c').prob_contract_fulfilled,self.solver.solve(kernel(evidence=.9),'c').prob_contract_fulfilled)
    def test_no_persistence_surface(self):
        self.assertFalse(hasattr(self.eval,'stage'));self.assertFalse(hasattr(self.eval,'outbox'))
    def test_no_authority_flags_override(self):
        r=self.run_one()
        with self.assertRaises(ValidationError):UtilityReceipt.model_validate({**r.model_dump(),'persist_escalation':True})
    def test_assessment_digest_changes_with_cost(self):
        self.assertNotEqual(self.run_one().assessment_digest,self.run_one(policy(estimated_cost_delta=D(6))).assessment_digest)
    def test_decimal_nan_rejected(self):
        with self.assertRaises(ValidationError):policy(estimated_cost_delta=D('NaN'))
    def test_negative_epoch_cost_rejected(self):
        with self.assertRaises(ValidationError):policy(epoch_costs=(D(-1),D(0)))
    def test_application_layering(self):
        root=Path(__file__).resolve().parents[1]/'src/app/application/simulation'
        for p in root.glob('*.py'):
            for n in ast.walk(ast.parse(p.read_text())):
                names=[a.name for a in n.names] if isinstance(n,ast.Import) else [n.module or ''] if isinstance(n,ast.ImportFrom) else []
                self.assertFalse(any(x.startswith(('numpy','torch','fastapi','app.infrastructure','app.interfaces')) for x in names),p)
    def test_nested_chain_unknown_fields_rejected(self):
        raw=policy().model_dump(mode='json');raw['chain']['unexpected']='x'
        with self.assertRaises(ValidationError):CandidateActionPolicy.model_validate(raw)
    def test_nested_edge_unknown_fields_rejected(self):
        raw=policy().model_dump(mode='json');raw['chain']['edges'][0]['unexpected']='x'
        with self.assertRaises(ValidationError):CandidateActionPolicy.model_validate(raw)


class BoundaryHardeningTests(unittest.TestCase):
    def setUp(self):
        self.eval=AgenticUtilityEvaluator(NumpyMarkovSolver())
        self.budget=SimulationBudget(max_horizon_epochs=2,max_wall_clock_ms=5000)
    def result(self,p=None):return self.eval.evaluate((scenario(),),(p or policy(),),self.budget)
    def test_unvalidated_policy_copy_is_rechecked(self):
        bad=policy().model_copy(update={'has_verified_evidence':'yes'})
        with self.assertRaises(ValidationError):self.result(bad)
    def test_unvalidated_budget_copy_is_rechecked(self):
        bad=self.budget.model_copy(update={'max_wall_clock_ms':99999})
        with self.assertRaises(ValidationError):self.eval.evaluate((scenario(),),(policy(),),bad)
    def test_unvalidated_scenario_copy_is_rechecked(self):
        bad=scenario().model_copy(update={'committed_cost':D(-1)})
        with self.assertRaises(ValidationError):self.eval.evaluate((bad,),(policy(),),self.budget)
    def test_clause_count_is_bounded(self):
        with self.assertRaisesRegex(ValueError,'clause budget'):self.eval.evaluate((scenario(),)*33,(),self.budget)
    def test_receipt_cannot_hide_horizon_incompleteness(self):
        r=self.result(policy(chain=kernel(loop=.5)))
        with self.assertRaises(ValidationError):UtilityReceipt.model_validate({**r.model_dump(),'incomplete':False})
    def test_receipt_cannot_forge_completed_count(self):
        r=self.result()
        with self.assertRaises(ValidationError):UtilityReceipt.model_validate({**r.model_dump(),'completed':0})
    def test_score_probability_must_match_projection(self):
        s=self.result().scores[0]
        with self.assertRaises(ValidationError):AgenticUtilityScore.model_validate({**s.model_dump(),'contract_fulfillment_prob':.1})
    def test_unsolved_rejected_score_cannot_assert_probability(self):
        s=self.result(policy(has_verified_evidence=False)).scores[0]
        with self.assertRaises(ValidationError):AgenticUtilityScore.model_validate({**s.model_dump(),'contract_fulfillment_prob':1})
    def test_passing_score_requires_cost_receipt(self):
        s=self.result().scores[0]
        with self.assertRaises(ValidationError):AgenticUtilityScore.model_validate({**s.model_dump(),'expected_regulatory_cost':None})


class SnapshotArtifactTests(unittest.TestCase):
    def setUp(self):
        import json,hashlib
        from app.infrastructure.simulation.snapshot_store import PinnedSnapshotProvider,SnapshotAsset,SnapshotArtifactError
        self.Provider=PinnedSnapshotProvider;self.Asset=SnapshotAsset;self.Error=SnapshotArtifactError
        self.encode=lambda obj:json.dumps(obj,sort_keys=True).encode()
        self.asset=lambda obj:SnapshotAsset(self.encode(obj),hashlib.sha256(self.encode(obj)).hexdigest())
        self.decode=lambda b:json.loads(b)
    def provider(self,assets=None,**kw):
        return self.Provider(assets if assets is not None else (self.asset({'id':'contract-0'}),),decode=self.decode,identity=lambda s:s['id'],**kw)
    def test_valid_pinned_snapshot(self):
        p=self.provider();self.assertEqual(p.get('contract-0'),{'id':'contract-0'});self.assertEqual(len(p),1)
    def test_unknown_snapshot_is_none(self):self.assertIsNone(self.provider().get('unknown'))
    def test_artifact_digest_is_exact(self):
        a=self.asset({'id':'contract-0'});self.assertEqual(self.provider((a,)).artifact_digest('contract-0'),a.expected_sha256)
    def test_tamper_rejected_before_decode(self):
        a=self.asset({'id':'contract-0'})
        with self.assertRaisesRegex(self.Error,'checksum'):self.provider((self.Asset(a.payload+b' ',a.expected_sha256),))
    def test_malformed_digest_rejected(self):
        with self.assertRaises(self.Error):self.provider((self.Asset(b'{}','x'*64),))
    def test_count_budget_no_truncation(self):
        with self.assertRaises(self.Error):self.provider((self.asset({'id':'a'}),self.asset({'id':'b'})),max_assets=1)
    def test_per_asset_byte_budget(self):
        with self.assertRaises(self.Error):self.provider(max_asset_bytes=1)
    def test_total_byte_budget(self):
        with self.assertRaises(self.Error):self.provider(max_total_bytes=1)
    def test_duplicate_identity_no_precedence(self):
        a=self.asset({'id':'a'})
        with self.assertRaisesRegex(self.Error,'duplicate'):self.provider((a,a))
    def test_conflicting_revisions_cannot_shadow(self):
        with self.assertRaisesRegex(self.Error,'duplicate'):self.provider((self.asset({'id':'a','rev':'1'}),self.asset({'id':'a','rev':'2'})))
    def test_returned_value_does_not_mutate_baseline(self):
        p=self.provider();s=p.get('contract-0');s['id']='changed';self.assertEqual(p.get('contract-0')['id'],'contract-0')
    def test_bytes_required_not_mutable_buffer(self):
        with self.assertRaises(self.Error):self.provider((self.Asset(bytearray(b'{}'),'0'*64),))
    def test_decoder_failure_sanitized(self):
        import hashlib
        asset=self.Asset(b'not-json',hashlib.sha256(b'not-json').hexdigest())
        with self.assertRaises(self.Error) as exc:self.provider((asset,))
        self.assertEqual(str(exc.exception),'snapshot decoding failed')
    def test_decoder_identity_drift_fails_closed(self):
        calls=[]
        def decode(b):calls.append(1);return {'id':'a' if len(calls)==1 else 'b'}
        p=self.Provider((self.asset({'id':'a'}),),decode=decode,identity=lambda s:s['id'])
        with self.assertRaises(self.Error):p.get('a')
    def test_invalid_budget_type(self):
        with self.assertRaises(self.Error):self.provider(max_assets=True)
