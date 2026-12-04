import ast
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
import unittest
from pydantic import ValidationError
from app.domain.contract.requirements import *
from app.domain.contract.markov_path import *
from app.application.simulation.markov_evaluator import ReferenceMarkovSolver
from app.application.simulation.utility_contracts import *
from app.application.simulation.agentic_evaluator import AgenticUtilityEvaluator
from app.application.simulation.dashboard_service import *
from app.interfaces.http.simulation_schemas import ContractPathsRequest


def fixtures():
    c=MarkovChain('m','v-1',('s',),'s',(MarkovTransitionEdge('s','FULFILLED',1,.8,'e'),))
    s=ClauseScenario(clause=CommercialContractClause('clause-0','contract-0','target-0',.8,D(100),D(1)),
        requirements=RequirementGraph((RequirementNode('pre-0',RequirementState.FULFILLED),)),baseline=c,success_value=D(100))
    snapshot=ContractSnapshot(contract_id='contract-0',revision='snapshot-1',source_digest='0'*64,scenarios=(s,))
    p=CandidateActionPolicy(policy_id='policy-0',clause_id='clause-0',baseline_revision='v-1',action_type='SYNTHETIC',
        estimated_cost_delta=D(1),currency='USD',has_verified_evidence=True,evidence_refs=('ev-0',),chain=c,epoch_costs=(D(0),)*12)
    return snapshot,p


class SnapshotPort:
    def __init__(self,snapshot):self.snapshot=snapshot;self.reads=0
    def get(self,id):self.reads+=1;return self.snapshot if id==self.snapshot.contract_id else None


class DashboardContractTests(unittest.TestCase):
    def setUp(self):
        self.snapshot,self.policy=fixtures();self.port=SnapshotPort(self.snapshot);solver=ReferenceMarkovSolver()
        self.service=SimulationDashboardService(self.port,AgenticUtilityEvaluator(solver),solver)
    def test_evaluation_source_revision(self):
        r=self.service.evaluate('contract-0',('clause-0',),(self.policy,),SimulationBudget(max_wall_clock_ms=5000))
        self.assertEqual(r.snapshot_revision,'snapshot-1');self.assertEqual(r.receipt.ranked_policy_ids,('policy-0',))
    def test_summary_is_baseline_not_candidate(self):
        r=self.service.summary('contract-0');self.assertEqual(r.projections[0].prob_contract_fulfilled,1)
        self.assertEqual(r.projections[0].model_revision,'v-1')
    def test_missing_contract(self):
        with self.assertRaises(LookupError):self.service.summary('unknown')
    def test_missing_clause(self):
        with self.assertRaises(LookupError):self.service.evaluate('contract-0',('other',),(),SimulationBudget())
    def test_duplicate_clause(self):
        with self.assertRaises(ValueError):self.service.evaluate('contract-0',('clause-0','clause-0'),(),SimulationBudget())
    def test_policy_outside_selected_clause(self):
        p=CandidateActionPolicy.model_validate({**self.policy.model_dump(),'clause_id':'other'})
        with self.assertRaises(ValueError):self.service.evaluate('contract-0',('clause-0',),(p,),SimulationBudget())
    def test_no_source_version_mutation(self):
        before=self.snapshot.model_dump_json();self.service.summary('contract-0');self.assertEqual(before,self.snapshot.model_dump_json())
    def test_no_persistence_method(self):
        self.assertFalse(hasattr(self.service,'stage'));self.assertFalse(hasattr(self.port,'save'))
    def test_live_snapshot_rejected(self):
        with self.assertRaises(ValidationError):ContractSnapshot.model_validate({**self.snapshot.model_dump(),'basis':'observed'})
    def test_private_identifier_syntax_rejected(self):
        with self.assertRaises(ValueError):self.service.summary('https://example.invalid/raw')
    def test_dto_roundtrip_actual_pydantic(self):
        req=ContractPathsRequest(contract_id='contract-0',clause_ids=('clause-0',),candidate_policies=(self.policy,))
        self.assertEqual(ContractPathsRequest.model_validate_json(req.model_dump_json()),req)
    def test_dto_persist_escalation_forbidden(self):
        with self.assertRaises(ValidationError):ContractPathsRequest(contract_id='contract-0',clause_ids=('clause-0',),persist_escalation=True)
    def test_dto_unknown_fields_forbidden(self):
        with self.assertRaises(ValidationError):ContractPathsRequest(contract_id='contract-0',clause_ids=('clause-0',),source_path='bad')
    def test_dto_duplicate_clauses_rejected(self):
        with self.assertRaises(ValidationError):ContractPathsRequest(contract_id='contract-0',clause_ids=('a','a'))
    def test_dto_candidate_limit(self):
        with self.assertRaises(ValidationError):ContractPathsRequest(contract_id='contract-0',clause_ids=('clause-0',),candidate_policies=(self.policy,)*2,budget=SimulationBudget(max_candidate_branches=1))
    def test_snapshot_contract_mismatch(self):
        bad=replace(self.snapshot.scenarios[0].clause,contract_id='other')
        sc=ClauseScenario.model_validate({**self.snapshot.scenarios[0].model_dump(),'clause':bad})
        with self.assertRaises(ValidationError):ContractSnapshot(contract_id='contract-0',revision='v',source_digest='0'*64,scenarios=(sc,))
    def test_http_static_security_and_routes(self):
        root=Path(__file__).resolve().parents[1];p=root/'src/app/interfaces/http/routes/simulation.py';tree=ast.parse(p.read_text())
        paths=[n.args[0].value for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ('get','post')]
        self.assertEqual(set(paths),{'/simulations/contract-paths','/simulations/contracts/{contract_id}/fulfillment-summary'})
        self.assertIn('Depends(require_token)',p.read_text())
        self.assertIn("'no-store'",p.read_text())
    def test_only_wiring_imports_infrastructure(self):
        root=Path(__file__).resolve().parents[1]
        for p in (root/'src/app/interfaces/http').rglob('*.py'):
            if p.name=='wiring.py':continue
            for n in ast.walk(ast.parse(p.read_text())):
                names=[a.name for a in n.names] if isinstance(n,ast.Import) else [n.module or ''] if isinstance(n,ast.ImportFrom) else []
                self.assertFalse(any(x.startswith(('app.infrastructure','numpy','torch')) for x in names),p)
    def test_application_no_framework_imports(self):
        root=Path(__file__).resolve().parents[1]
        p=root/'src/app/application/simulation/dashboard_service.py'
        for n in ast.walk(ast.parse(p.read_text())):
            names=[a.name for a in n.names] if isinstance(n,ast.Import) else [n.module or ''] if isinstance(n,ast.ImportFrom) else []
            self.assertFalse(any(x.startswith(('fastapi','starlette','numpy','app.infrastructure')) for x in names),p)


class PinnedSnapshotIntegrationTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        from app.infrastructure.simulation.snapshot_store import PinnedSnapshotProvider,SnapshotAsset
        from app.infrastructure.simulation.numpy_markov_solver import NumpyMarkovSolver
        self.snapshot,self.policy=fixtures();payload=self.snapshot.model_dump_json().encode()
        self.artifact_digest=hashlib.sha256(payload).hexdigest()
        self.provider=PinnedSnapshotProvider((SnapshotAsset(payload,self.artifact_digest),),
            decode=ContractSnapshot.model_validate_json,identity=lambda s:s.contract_id)
        solver=NumpyMarkovSolver()
        self.service=SimulationDashboardService(self.provider,AgenticUtilityEvaluator(solver),solver)
    def test_numpy_assessment_through_pinned_provider(self):
        r=self.service.evaluate('contract-0',('clause-0',),(self.policy,),SimulationBudget(max_wall_clock_ms=5000))
        self.assertEqual(r.receipt.ranked_policy_ids,('policy-0',))
        self.assertEqual(r.receipt.scores[0].projection.method,'numpy-solve')
    def test_source_digest_not_confused_with_transport_digest(self):
        r=self.service.summary('contract-0')
        self.assertEqual(r.source_digest,'0'*64)
        self.assertNotEqual(r.source_digest,self.provider.artifact_digest('contract-0'))
    def test_repeated_assessment_keeps_snapshot_bytes(self):
        before=self.provider.get('contract-0').model_dump_json()
        self.service.summary('contract-0');self.service.summary('contract-0')
        self.assertEqual(before,self.provider.get('contract-0').model_dump_json())
    def test_provider_returns_fresh_snapshot_instances(self):
        self.assertIsNot(self.provider.get('contract-0'),self.provider.get('contract-0'))
    def test_provider_error_is_server_unavailable_not_payload_echo(self):
        class Broken:
            def get(self,key):raise ValueError('sensitive-source-detail')
        s=SimulationDashboardService(Broken(),None,None)
        with self.assertRaises(SnapshotReadError) as exc:s.summary('contract-0')
        self.assertEqual(str(exc.exception),'snapshot unavailable')
    def test_malformed_provider_result_fails_closed(self):
        class Broken:
            def get(self,key):return {'contract_id':'contract-0'}
        with self.assertRaises(SnapshotReadError):SimulationDashboardService(Broken(),None,None).summary('contract-0')
    def test_transport_valid_live_basis_rejected_by_real_decoder(self):
        import hashlib,json
        from app.infrastructure.simulation.snapshot_store import PinnedSnapshotProvider,SnapshotAsset,SnapshotArtifactError
        raw=self.snapshot.model_dump(mode='json');raw['basis']='observed';payload=json.dumps(raw).encode()
        with self.assertRaises(SnapshotArtifactError):
            PinnedSnapshotProvider((SnapshotAsset(payload,hashlib.sha256(payload).hexdigest()),),decode=ContractSnapshot.model_validate_json,identity=lambda s:s.contract_id)
    def test_no_review_event_emitted_by_evaluation(self):
        r=self.service.evaluate('contract-0',('clause-0',),(),SimulationBudget())
        self.assertTrue(r.receipt.hold_recommended);self.assertFalse(r.receipt.persist_escalation)
        self.assertFalse(hasattr(self.provider,'outbox'))


class OfflineReplayTests(unittest.TestCase):
    def run_cli(self,output,*,sha=None,request_path=None):
        import json,subprocess,sys
        root=Path(__file__).resolve().parents[1]
        fixtures_dir=root/'tests/fixtures/simulations'
        pin=json.loads((fixtures_dir/'artifact-pin.json').read_text())
        return subprocess.run([sys.executable,str(root/'scripts/replay_contract_simulation.py'),
            '--snapshot',str(fixtures_dir/'contract-0.snapshot.json'),'--sha256',sha or pin['sha256'],
            '--request',str(request_path or fixtures_dir/'contract-0.request.json'),'--output',str(output)],
            capture_output=True,text=True)
    def test_actual_offline_cli_numpy_replay(self):
        import tempfile,json
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/'report.json';p=self.run_cli(output)
            self.assertEqual(p.returncode,0,p.stderr)
            report=json.loads(output.read_text())
            self.assertEqual(report['execution'],'offline_numpy_not_http')
            self.assertFalse(report['persisted']);self.assertFalse(report['events_emitted'])
            self.assertEqual(report['assessment']['receipt']['scores'][0]['projection']['method'],'numpy-solve')
    def test_cli_tamper_never_writes_output(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/'report.json';p=self.run_cli(output,sha='f'*64)
            self.assertEqual(p.returncode,1);self.assertFalse(output.exists())
    def test_cli_refuses_to_overwrite(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/'report.json';output.write_text('keep-existing')
            p=self.run_cli(output);self.assertEqual(p.returncode,1);self.assertEqual(output.read_text(),'keep-existing')
    def test_cli_rejects_invalid_request_before_output(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/'report.json';request=Path(tmp)/'bad.json';request.write_text('{"raw_source":true}')
            p=self.run_cli(output,request_path=request)
            self.assertEqual(p.returncode,1);self.assertFalse(output.exists())
            self.assertNotIn('raw_source',p.stderr)
