"""Acceptance tests for docs/architecture/SAFEGUARD_ADOPTION.md, "Command key bound to its request". Synthetic only."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from app.application.persistence.services import (BINDING_NAMESPACE, BINDING_TYPE, CommandKeyReuse,  # noqa: E402
                                                  binding_id, request_fingerprint, run_once)
from app.infrastructure.persistence import build_memory  # noqa: E402

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
KIND = "workspace.provision"


class Fingerprint(unittest.TestCase):
    def test_key_order_does_not_change_it_and_content_does(self):
        a = request_fingerprint(KIND, {"name": "north", "seats": 3})
        self.assertEqual(a, request_fingerprint(KIND, {"seats": 3, "name": "north"}))
        self.assertNotEqual(a, request_fingerprint(KIND, {"name": "north", "seats": 4}))
        self.assertNotEqual(a, request_fingerprint("workspace.rename", {"name": "north", "seats": 3}))
        self.assertRegex(a, r"^[0-9a-f]{64}$")

    def test_a_request_that_is_not_plain_json_is_refused(self):
        with self.assertRaises(ValueError):
            request_fingerprint(KIND, {"ratio": float("nan")})
        with self.assertRaises(TypeError):
            request_fingerprint(KIND, {"when": NOW})

    def test_binding_identity_is_pinned(self):
        self.assertEqual(BINDING_TYPE, "command.binding")
        self.assertEqual(BINDING_NAMESPACE, UUID("6b4d80d7-d5ea-5de3-9d28-e08fff3876b3"))
        self.assertEqual(binding_id("cmd-1"), UUID("b60bdefb-4292-58bf-8eae-0c373ff690bc"))
        self.assertNotEqual(binding_id("cmd-1"), binding_id("cmd-2"))


class RunOnce(unittest.TestCase):
    def setUp(self):
        self.uow = build_memory()
        self.calls = []

    def act(self, name):
        def action(uow):
            self.calls.append(name)
            return f"workspace:{name}"
        return action

    def test_failure_reproduced_an_unbound_replay_answers_a_different_request(self):
        first = run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"))
        second = run_once(self.uow, "cmd-1", KIND, NOW, self.act("south"))
        self.assertEqual(second, first)
        self.assertEqual(second.result_ref, "workspace:north")  # the caller asked for south and was told north
        self.assertEqual(self.calls, ["north"])

    def test_same_key_and_same_request_replays_the_first_outcome(self):
        fp = request_fingerprint(KIND, {"name": "north"})
        first = run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"), fingerprint=fp)
        again = run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"), fingerprint=fp)
        self.assertEqual(again, first)
        self.assertEqual(self.calls, ["north"])

    def test_same_key_and_different_request_is_refused_and_does_nothing(self):
        run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"), fingerprint=request_fingerprint(KIND, {"name": "north"}))
        with self.assertRaises(CommandKeyReuse):
            run_once(self.uow, "cmd-1", KIND, NOW, self.act("south"), fingerprint=request_fingerprint(KIND, {"name": "south"}))
        self.assertEqual(self.calls, ["north"])
        with self.uow() as uow:
            self.assertEqual(uow.commands.get("cmd-1").result_ref, "workspace:north")
            self.assertEqual(len(uow.aggregates.history(BINDING_TYPE, binding_id("cmd-1"))), 1)

    def test_same_key_and_different_command_type_is_refused(self):
        fp = request_fingerprint(KIND, {"name": "north"})
        run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"), fingerprint=fp)
        with self.assertRaises(CommandKeyReuse):
            run_once(self.uow, "cmd-1", "workspace.rename", NOW, self.act("north"), fingerprint=fp)
        self.assertEqual(self.calls, ["north"])

    def test_a_command_recorded_without_a_binding_cannot_be_vouched_for(self):
        run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"))
        with self.assertRaises(CommandKeyReuse):
            run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"), fingerprint=request_fingerprint(KIND, {"name": "north"}))
        self.assertEqual(self.calls, ["north"])

    def test_binding_and_command_commit_together_or_not_at_all(self):
        def failing(uow):
            raise RuntimeError("synthetic failure after the work started")
        fp = request_fingerprint(KIND, {"name": "north"})
        with self.assertRaises(RuntimeError):
            run_once(self.uow, "cmd-1", KIND, NOW, failing, fingerprint=fp)
        with self.uow() as uow:
            self.assertIsNone(uow.commands.get("cmd-1"))
            self.assertIsNone(uow.aggregates.get(BINDING_TYPE, binding_id("cmd-1")))
        rec = run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"), fingerprint=fp)
        self.assertEqual(rec.result_ref, "workspace:north")
        with self.uow() as uow:
            bound = uow.aggregates.get(BINDING_TYPE, binding_id("cmd-1"))
        self.assertEqual(bound.payload, {"command_id": "cmd-1", "command_type": KIND, "fingerprint": fp})
        self.assertEqual(bound.command_id, "cmd-1")

    def test_a_malformed_fingerprint_is_refused_before_anything_runs(self):
        for bad in ("", "abc", "A" * 64, 7, "g" * 64):
            with self.assertRaises(ValueError):
                run_once(self.uow, "cmd-1", KIND, NOW, self.act("north"), fingerprint=bad)
        self.assertEqual(self.calls, [])

    def test_calls_without_a_fingerprint_behave_as_before(self):
        rec = run_once(self.uow, "cmd-9", KIND, NOW, self.act("north"))
        self.assertEqual(rec.outcome, "applied")
        with self.uow() as uow:
            self.assertIsNone(uow.aggregates.get(BINDING_TYPE, binding_id("cmd-9")))


if __name__ == "__main__":
    unittest.main()
