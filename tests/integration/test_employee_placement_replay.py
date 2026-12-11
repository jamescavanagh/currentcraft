"""Exercise same-revision replay through the enterprise persistence boundary."""
from pathlib import Path
import unittest

from app.application.enterprise.services import capture_snapshot, hydrate_snapshot, restore_snapshot
from app.domain.shared.facts import unknown
from app.infrastructure.enterprise.wiring import build_fixture_with_selection
from app.infrastructure.persistence.memory import MemoryStore


class EmployeePlacementReplayTests(unittest.TestCase):
    def test_explicit_default_placement_replays_as_the_same_payload(self):
        inputs = build_fixture_with_selection(Path(__file__).resolve().parents[2] / "references")
        raw = inputs.snapshot.model_dump(mode="json")
        employee = next(record for record in raw["records"] if record["kind"] == "employee")
        fields = ("office_id", "manager_employee_id")
        for field in fields:
            employee.pop(field, None)

        original = hydrate_snapshot(raw)
        store = MemoryStore()
        self.assertEqual(capture_snapshot(store, original, selection=inputs.selection).version, 1)

        for field in fields:
            employee[field] = unknown()
        replay = hydrate_snapshot(raw)
        employee_id = next(record.entity_id for record in replay.records if record.kind == "employee")
        saved = capture_snapshot(store, replay, expected_version=1, selection=inputs.selection)
        self.assertEqual(saved.version, 2)
        self.assertEqual(restore_snapshot(store, original.snapshot_id), original)
        with store() as uow:
            history = uow.aggregates.history("enterprise_entity", employee_id)
            self.assertEqual([record.version for record in history], [1])
            for field in fields:
                self.assertNotIn(field, history[0].payload)
