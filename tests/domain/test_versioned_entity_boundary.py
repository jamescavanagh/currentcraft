"""Regression checks for the separation of capture entities from placeholders."""
from pathlib import Path
import sys
import unittest
from uuid import UUID

from pydantic import BaseModel, ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from app.domain.employee.employee_entity import Employee
from app.domain.shared.scaffold_record import ScaffoldRecord
from app.domain.versioning import VersionedEntity
from app.domain.workforce.agent import Agent
from app.domain.workforce.contributor import Contributor
from app.domain.workforce.resource import Resource


class VersionedEntityBoundaryTests(unittest.TestCase):
    def test_capture_and_placeholder_bases_are_separate(self):
        self.assertEqual(VersionedEntity.__bases__, (BaseModel,))
        self.assertIsNone(ScaffoldRecord().entity_id)
        self.assertEqual(ScaffoldRecord().definition_status, "unreviewed-scaffold")
        self.assertIs(Resource.__base__, VersionedEntity)
        for cls in (Employee, Contributor, Agent):
            with self.subTest(kind=cls.__name__):
                self.assertIs(cls.__base__, Resource)
                self.assertFalse(issubclass(cls, ScaffoldRecord))

    def test_resource_wire_shape_and_unaccepted_status_are_unchanged(self):
        entity_id = UUID(int=42)
        evidence_id = UUID(int=43)
        unknown_fact = {"value": None, "epistemic_status": "unknown",
                        "missing_reason": "not supplied", "evidence_ids": []}
        known_name = {"value": "Example resource", "epistemic_status": "observed",
                      "missing_reason": None, "evidence_ids": [str(evidence_id)]}
        for cls, kind, fields in (
            (Resource, "resource", ()),
            (Employee, "employee", ("employment_kind",)),
            (Contributor, "contributor", ("provider_party_id",)),
            (Agent, "agent", ("model_reference",)),
        ):
            with self.subTest(kind=kind):
                record = cls(entity_id=entity_id, record_version=2, name=known_name,
                             external_refs=({"namespace": "example", "key": "synthetic"},),
                             evidence_ids=(evidence_id,))
                self.assertEqual(record.model_dump(mode="json"), {
                    "entity_id": str(entity_id), "definition_status": "v1-proposal",
                    "schema_version": "enterprise-v1.1", "record_version": 2,
                    "external_refs": [{"namespace": "example", "key": "synthetic"}],
                    "evidence_ids": [str(evidence_id)], "kind": kind, "party_id": unknown_fact,
                    "name": known_name, **dict.fromkeys(fields, unknown_fact),
                })
                payload = record.model_dump_json()
                self.assertEqual(cls.model_validate_json(payload).model_dump_json(), payload)
                self.assertFalse(record.permits("release"))
                with self.assertRaises(NotImplementedError):
                    record.require_accepted_definition()

    def test_versioned_model_still_enforces_identity_and_capture_rules(self):
        entity_id = UUID(int=42)
        for kwargs in ({}, {"entity_id": None}, {"entity_id": entity_id, "record_version": 0},
                       {"entity_id": entity_id, "record_version": "1"},
                       {"entity_id": entity_id, "unexpected": True},
                       {"entity_id": entity_id, "evidence_ids": (entity_id, entity_id)}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                VersionedEntity(**kwargs)
        with self.assertRaises(ValidationError):
            VersionedEntity(entity_id=entity_id).record_version = 2
