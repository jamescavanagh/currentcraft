"""Required before PR 3 acceptance. Real FastAPI/TestClient only; no framework stand-ins.

Run explicitly in the complete checkout with the API extra:
PYTHONPATH=src python3 -m unittest discover -s tests -p simulation_http_runtime_checks.py -v
"""
import unittest


class SimulationHttpRuntimeChecks(unittest.TestCase):
    def setUp(self):
        # If missing, import fails visibly. This module is not auto-discovered as a passing skip.
        from fastapi.testclient import TestClient
        from types import SimpleNamespace as NS
        from app.interfaces.http.app import create_app
        from test_simulation_dashboard_contracts import fixtures,SnapshotPort
        from app.application.simulation.dashboard_service import SimulationDashboardService
        from app.application.simulation.agentic_evaluator import AgenticUtilityEvaluator
        from app.application.simulation.markov_evaluator import ReferenceMarkovSolver
        snapshot,self.policy=fixtures();self.snapshot=snapshot;self.solver=ReferenceMarkovSolver()
        self.service=SimulationDashboardService(SnapshotPort(snapshot),AgenticUtilityEvaluator(self.solver),self.solver)
        self.container=NS(settings=NS(api_token='synthetic-token'),simulation_service=self.service)
        async def close():pass
        self.container.close=close
        async def factory():return self.container
        self.client=TestClient(create_app(factory));self.client.__enter__()
        self.headers={'Authorization':'Bearer synthetic-token'}
    def tearDown(self):self.client.__exit__(None,None,None)
    def test_missing_bearer(self):
        self.assertEqual(self.client.get('/v1/simulations/contracts/contract-0/fulfillment-summary').status_code,401)
    def test_summary(self):
        r=self.client.get('/v1/simulations/contracts/contract-0/fulfillment-summary',headers=self.headers)
        self.assertEqual(r.status_code,200);self.assertEqual(r.headers.get('cache-control'),'no-store')
        self.assertFalse(r.json()['projections'][0]['authorizes_execution'])
    def test_disabled_service(self):
        self.container.simulation_service=None
        self.assertEqual(self.client.get('/v1/simulations/contracts/contract-0/fulfillment-summary',headers=self.headers).status_code,503)
    def test_post_real_dto(self):
        from app.interfaces.http.simulation_schemas import ContractPathsRequest
        dto=ContractPathsRequest(contract_id='contract-0',clause_ids=('clause-0',),candidate_policies=(self.policy,))
        r=self.client.post('/v1/simulations/contract-paths',json=dto.model_dump(mode='json'),headers=self.headers)
        self.assertEqual(r.status_code,200);self.assertFalse(r.json()['receipt']['persist_escalation'])
    def test_staging_not_exposed(self):
        r=self.client.post('/v1/simulations/contract-paths',json={'contract_id':'contract-0','clause_ids':['clause-0'],'persist_escalation':True},headers=self.headers)
        self.assertEqual(r.status_code,422)
    def test_unknown_contract_opaque_404(self):
        self.assertEqual(self.client.get('/v1/simulations/contracts/unknown/fulfillment-summary',headers=self.headers).status_code,404)
    def test_openapi_real_generation(self):
        from app.interfaces.http.app import create_app
        schema=create_app().openapi()
        self.assertIn('/v1/simulations/contract-paths',schema['paths'])
