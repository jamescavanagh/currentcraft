"""Legacy Project payloads replay without a new immutable entity revision."""
from pathlib import Path
import unittest

from app.application.enterprise.services import capture_snapshot, hydrate_snapshot
from app.application.persistence.contracts import VersionedRecord
from app.domain.project.project_entity import Project
from app.domain.shared.facts import unknown
from app.infrastructure.enterprise.wiring import build_fixture_with_selection
from app.infrastructure.persistence.memory import MemoryStore


class ProjectSizeReplayTests(unittest.TestCase):
    def test_legacy_project_replays_with_explicit_default_size(self):
        inputs = build_fixture_with_selection(Path(__file__).resolve().parents[2] / "references")
        snapshot = inputs.snapshot
        raw = snapshot.model_dump(mode="json")
        project = next(record for record in raw["records"] if record["kind"] == "project")
        project.pop("project_size", None)
        legacy_payload = dict(project)
        baseline = hydrate_snapshot(raw)
        store = MemoryStore()
        entity = next(record for record in baseline.records if record.kind == "project")
        with store() as uow:
            uow.aggregates.save(VersionedRecord(
                aggregate_type="enterprise_entity", aggregate_id=entity.entity_id,
                version=entity.record_version, schema_version=entity.schema_version,
                payload=legacy_payload, recorded_at=snapshot.captured_at,
            ), None)
            uow.commit()
        capture_snapshot(store, baseline, selection=inputs.selection)

        project["project_size"] = unknown()
        replay = hydrate_snapshot(raw)
        saved = capture_snapshot(store, replay, expected_version=1, selection=inputs.selection)
        self.assertEqual(saved.version, 2)
        with store() as uow:
            history = uow.aggregates.history("enterprise_entity", entity.entity_id)
            self.assertEqual([record.version for record in history], [1])
            self.assertEqual(history[0].payload, legacy_payload)

    def test_reasoned_unknown_size_is_preserved(self):
        project = Project(entity_id="00000000-0000-0000-0000-000000000001", project_size={**unknown(), "missing_reason": "source label missing"})
        self.assertEqual(project.model_dump(mode="json")["project_size"]["missing_reason"], "source label missing")
