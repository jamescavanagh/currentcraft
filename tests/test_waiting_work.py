"""Acceptance tests for docs/architecture/SAFEGUARD_ADOPTION.md, "Bound on work that waits for a person". Synthetic only."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from app.application.common.waiting import (WaitingBound, WaitingReading, WaitingWorkPort,  # noqa: E402
                                            WaitingWorkRefused, admit_waiting)
from app.application.persistence.bounded_review import REVIEW_QUEUE, BoundedDeletionReviewGate  # noqa: E402
from app.application.persistence.deletion_review import DeletionBlocked, DeletionReviewGate, ObjectInventory  # noqa: E402
from app.infrastructure.persistence import build_memory  # noqa: E402
from tests.test_simulation_layering import imports  # noqa: E402

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
MIN = timedelta(minutes=1)


def reading(waiting, oldest=None, observed=NOW, queue=REVIEW_QUEUE):
    return WaitingReading(queue, waiting, oldest, observed)


class Inventory:
    def inspect(self, object_ref):
        return ObjectInventory(object_ref=object_ref, content_sha256="a" * 64, storage_version="v1", generation="g1",
                               reference_count=0, hold_count=0, lease_count=0, retention_allows_delete=True,
                               available=True, observed_at=NOW)


class Authority:
    def can_review_deletion(self, principal, object_ref):
        return principal == "reviewer"


class Counting:
    """Synthetic backlog: counts what the test says is pending."""

    def __init__(self):
        self.pending = []
        self.observed = None

    def reading(self, queue):
        return WaitingReading(queue, len(self.pending), min(self.pending) if self.pending else None, self.observed or NOW)


class Admission(unittest.TestCase):
    def test_under_the_bound_is_admitted(self):
        d = admit_waiting(reading(2, NOW - MIN), WaitingBound(3), NOW)
        self.assertTrue(d.admitted)
        self.assertEqual(d.reason, "ok")

    def test_at_the_bound_is_refused_as_full(self):
        d = admit_waiting(reading(3, NOW - MIN), WaitingBound(3), NOW)
        self.assertEqual((d.admitted, d.reason), (False, "full"))

    def test_an_old_item_stops_intake_only_when_an_age_is_set(self):
        r = reading(1, NOW - timedelta(days=3))
        self.assertTrue(admit_waiting(r, WaitingBound(3), NOW).admitted)
        d = admit_waiting(r, WaitingBound(3, max_age=timedelta(days=2)), NOW)
        self.assertEqual((d.admitted, d.reason), (False, "stalled"))

    def test_an_old_or_future_reading_admits_nothing(self):
        bound = WaitingBound(3)
        self.assertEqual(admit_waiting(reading(0, observed=NOW - 6 * MIN), bound, NOW).reason, "stale_reading")
        self.assertEqual(admit_waiting(reading(0, observed=NOW + MIN), bound, NOW).reason, "stale_reading")
        self.assertTrue(admit_waiting(reading(0, observed=NOW - 5 * MIN), bound, NOW).admitted)

    def test_malformed_readings_and_bounds_are_refused(self):
        naive = datetime(2026, 12, 12, 12, 0)
        for args in (("", 0, None, NOW), ("q", -1, None, NOW), ("q", True, None, NOW), ("q", 1, None, NOW),
                     ("q", 0, NOW, NOW), ("q", 1, NOW + MIN, NOW), ("q", 0, None, naive), ("q", 1, naive, NOW)):
            with self.assertRaises(ValueError, msg=args):
                WaitingReading(*args)
        for kwargs in ({"max_waiting": 0}, {"max_waiting": 1.5}, {"max_waiting": 1, "max_age": timedelta(0)},
                       {"max_waiting": 1, "max_reading_age": timedelta(0)}):
            with self.assertRaises(ValueError, msg=kwargs):
                WaitingBound(**kwargs)
        with self.assertRaises(ValueError):
            admit_waiting(reading(0), WaitingBound(1), naive)

    def test_module_is_pure_python(self):
        mods = imports(ROOT / "src" / "app" / "application" / "common" / "waiting.py")
        self.assertFalse({m for m in mods if m.split(".")[0] in {"app", "pydantic", "numpy", "os", "threading"}})


class ReviewIntake(unittest.TestCase):
    def setUp(self):
        self.gate = DeletionReviewGate(build_memory(), Inventory(), Authority())
        self.backlog = Counting()
        self.bounded = BoundedDeletionReviewGate(self.gate, self.backlog, WaitingBound(2, max_age=timedelta(hours=12)))

    def ask(self, n, at=NOW):
        review = self.bounded.request(f"object-{n}", "requester", "synthetic reason", at)
        self.backlog.pending.append(review.requested_at)
        return review

    def test_failure_reproduced_the_plain_gate_accepts_without_limit(self):
        accepted = [self.gate.request(f"object-{n}", "requester", "synthetic reason", NOW) for n in range(25)]
        self.assertEqual(len({r.review_id for r in accepted}), 25)  # nobody was told that 25 reviews now wait

    def test_requests_stop_at_the_bound_and_resume_after_a_decision(self):
        self.assertIsInstance(self.backlog, WaitingWorkPort)
        first, _ = self.ask(1), self.ask(2)
        with self.assertRaises(WaitingWorkRefused) as caught:
            self.ask(3)
        self.assertEqual(caught.exception.decision.reason, "full")
        self.assertEqual(len(self.backlog.pending), 2)
        decided = self.bounded.decide(first.review_id, "reviewer", False, "synthetic rationale", NOW + MIN)
        self.assertEqual(decided.status, "rejected")
        self.backlog.pending.remove(first.requested_at)
        self.backlog.observed = NOW + MIN
        self.assertEqual(self.ask(3, NOW + MIN).status, "pending")

    def test_a_refusal_never_reaches_the_gate(self):
        self.backlog.pending = [NOW, NOW]
        calls = []
        self.gate.request = lambda *a, **k: calls.append(a)
        with self.assertRaises(WaitingWorkRefused):
            self.bounded.request("object-9", "requester", "synthetic reason", NOW)
        self.assertEqual(calls, [])

    def test_a_queue_that_is_not_draining_stops_intake(self):
        self.backlog.pending = [NOW - timedelta(hours=13)]
        with self.assertRaises(WaitingWorkRefused) as caught:
            self.ask(1)
        self.assertEqual(caught.exception.decision.reason, "stalled")

    def test_decisions_and_checks_pass_through_when_full(self):
        review = self.ask(1)
        self.backlog.pending = [NOW, NOW, NOW]
        approved = self.bounded.decide(review.review_id, "reviewer", True, "synthetic rationale", NOW + MIN)
        self.assertEqual(approved.status, "approved")
        self.assertEqual(self.bounded.check_review(review.review_id, NOW + 2 * MIN).review_id, review.review_id)

    def test_the_gates_own_refusals_are_unchanged(self):
        with self.assertRaises(DeletionBlocked):
            self.bounded.decide(self.ask(1).review_id, "requester", True, "synthetic rationale", NOW + MIN)

    def test_a_reading_for_another_queue_is_refused(self):
        class Wrong:
            def reading(self, queue):
                return WaitingReading("other", 0, None, NOW)
        with self.assertRaises(ValueError):
            BoundedDeletionReviewGate(self.gate, Wrong(), WaitingBound(2)).request("object-1", "requester", "r", NOW)

    def test_wrapper_imports_no_adapter(self):
        mods = imports(ROOT / "src" / "app" / "application" / "persistence" / "bounded_review.py")
        self.assertFalse({m for m in mods if m.startswith(("app.infrastructure", "app.interfaces", "app.domain"))})


if __name__ == "__main__":
    unittest.main()
