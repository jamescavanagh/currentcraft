"""Real HTTP compatibility regression for the pinned API dependency set.

This intentionally imports the real framework and actual application: do not replace
with a mock or a skip. The public CI script explicitly requires this test module.
"""
import unittest
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
import tomllib

from fastapi.testclient import TestClient
from app.interfaces.http.app import create_app

ROOT = Path(__file__).resolve().parents[1]


class HttpTelemetryCompatibility(unittest.TestCase):
    def test_api_extra_carries_the_temporary_pin(self):
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text())
        api = project['project']['optional-dependencies']['api']
        self.assertEqual(api.count('opentelemetry-api==1.45.3'), 1)

    def test_resolved_telemetry_matches_the_pin(self):
        self.assertEqual(version('opentelemetry-api'), '1.45.3')

    def test_real_health_and_auth_requests(self):
        # Use real FastAPI/TestClient and an injected, non-network container.
        # Exercise successful and rejected requests: both traversed the failing
        # FastAPI telemetry path, even though application routes did not change.
        async def close():
            pass

        async def factory():
            return SimpleNamespace(settings=SimpleNamespace(api_token='synthetic-token'), close=close)

        with TestClient(create_app(factory)) as client:
            health = client.get('/healthz')
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json()['status'], 'ok')
            missing = client.get('/v1/auth/check')
            self.assertEqual(missing.status_code, 401)
            authorized = client.get('/v1/auth/check', headers={'Authorization': 'Bearer synthetic-token'})
            self.assertEqual(authorized.status_code, 200)
            self.assertTrue(authorized.json()['authenticated'])


if __name__ == '__main__':
    unittest.main()
