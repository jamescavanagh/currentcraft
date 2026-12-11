"""Project size through snapshot capture: known values, reasoned unknowns and revisions."""
from pathlib import Path
import unittest
from uuid import UUID

from app.application.enterprise.services import capture_snapshot, hydrate_snapshot, restore_snapshot
from app.application.persistence.contracts import VersionConflict
from app.domain.shared.facts import unknown
from app.infrastructure.enterprise.wiring import build_fixture_with_selection, fixture_id
from app.infrastructure.persistence.memory import MemoryStore

ROOT = Path(__file__).resolve().parents[2]


class ProjectSizeCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        inputs = build_fixture_with_selection(ROOT / "references")
        cls.snapshot, cls.selection = inputs.snapshot, inputs.selection

    def with_size(self, size, record_version=1):
        raw = self.snapshot.model_dump(mode="json")
        project = next(record for record in raw["records"] if record["kind"] == "project")
        project["project_size"], project["record_version"] = size, record_version
        return hydrate_snapshot(raw), UUID(project["entity_id"])

    def stored(self, store, entity_id):
        with store() as uow:
            return [record.payload for record in uow.aggregates.history("enterprise_entity", entity_id)]

    def test_observed_size_round_trips_through_capture(self):
        size = {"value": "Example size A", "epistemic_status": "observed", "evidence_ids": [str(fixture_id(1))]}
        snapshot, entity_id = self.with_size(size)
        store = MemoryStore()
        capture_snapshot(store, snapshot, selection=self.selection)
        self.assertEqual(self.stored(store, entity_id)[0]["project_size"]["value"], "Example size A")
        self.assertEqual(restore_snapshot(store, snapshot.snapshot_id), snapshot)

    def test_reasoned_unknown_is_persisted_not_dropped(self):
        snapshot, entity_id = self.with_size({**unknown(), "missing_reason": "size label unmapped"})
        store = MemoryStore()
        capture_snapshot(store, snapshot, selection=self.selection)
        self.assertEqual(self.stored(store, entity_id)[0]["project_size"]["missing_reason"], "size label unmapped")

    def test_changing_size_requires_the_next_immutable_revision(self):
        store = MemoryStore()
        capture_snapshot(store, self.snapshot, selection=self.selection)
        size = {"value": "Example size B", "epistemic_status": "observed", "evidence_ids": [str(fixture_id(1))]}
        changed, entity_id = self.with_size(size)
        with self.assertRaises(VersionConflict):
            capture_snapshot(store, changed, expected_version=1, selection=self.selection)
        revised, _ = self.with_size(size, record_version=2)
        capture_snapshot(store, revised, expected_version=1, selection=self.selection)
        history = self.stored(store, entity_id)
        self.assertEqual(len(history), 2)
        self.assertNotIn("project_size", history[0])
        self.assertEqual(history[1]["project_size"]["value"], "Example size B")


if __name__ == "__main__":
    unittest.main()
