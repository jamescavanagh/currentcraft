import unittest
from uuid import UUID

from pydantic import ValidationError

from app.domain.project.project_entity import Project


class ProjectSizeTests(unittest.TestCase):
    def setUp(self):
        self.identity = UUID(int=1)
        self.evidence = UUID(int=2)

    def test_legacy_payload_preserves_identity_and_version(self):
        project = Project.model_validate({"entity_id": self.identity, "record_version": 7})
        self.assertEqual((project.entity_id, project.record_version), (self.identity, 7))
        self.assertEqual(project.project_size.epistemic_status, "unknown")
        self.assertIsNone(project.project_size.value)

    def test_observed_size_round_trips_without_deriving_a_tier(self):
        project = Project(entity_id=self.identity, project_size={
            "value": "Example size A", "epistemic_status": "observed", "evidence_ids": [self.evidence],
        })
        self.assertEqual(Project.model_validate_json(project.model_dump_json()), project)
        self.assertEqual(project.project_size.value, "Example size A")

    def test_rejects_unbacked_size_and_commercial_amount(self):
        for extra in ({"project_size": {"value": "Example size A", "epistemic_status": "observed"}},
                      {"project_size": {"value": "   ", "epistemic_status": "observed", "evidence_ids": [self.evidence]}},
                      {"total_value": 12}):
            with self.subTest(extra=extra), self.assertRaises(ValidationError):
                Project.model_validate({"entity_id": self.identity, **extra})
