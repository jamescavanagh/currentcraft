"""Acceptance tests for docs/architecture/SHARED_STATE.md. Synthetic inputs only.

Each safeguard has at least one test that reproduces the failure it exists to prevent.
"""
import doctest
import importlib.util
import json
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import get_args
from unittest import mock
from uuid import UUID

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from pydantic import ValidationError  # noqa: E402

from app.application import shared_state as SS  # noqa: E402
from app.application.shared_state import (BoundedInbox, CorruptState, IdempotencyLedger, Invariant,  # noqa: E402
                                          InvariantSet, OwnershipMap, Proposal, Receipt, ReceiptStatus, ScopeClosed,
                                          Section, SectionWrite, SharedStateDocument, SharedStateService, Snapshot,
                                          StaleDocument, StateDiverged, TransitionRefused, WorkScope, admit,
                                          canonical_bytes, canonical_digest, compare_copy, exchange, stale_names,
                                          transition)
from app.infrastructure.persistence import build_memory  # noqa: E402
from app.infrastructure.shared_state import (AGGREGATE_TYPE, PAYLOAD_SCHEMA, AggregateStateBackup,  # noqa: E402
                                             JsonFileStateStore, MemoryChannel, MemoryStateBackup, MemoryStateStore)
from tests.test_simulation_layering import HEAVY, imports, py_files  # noqa: E402

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
STATE = UUID(int=7)
STOCK, LABELS = "artifact.stock", "artifact.labels"
OWNERS = OwnershipMap({"stock": STOCK, "notes": STOCK, "labels": LABELS})


def write(section, revision, **payload):
    return SectionWrite(section=section, expected_revision=revision, payload=payload)


def proposal(key, participant, *writes):
    return Proposal(operation_id=key, participant=participant, writes=writes)


def stock(key, revision, available, reserved, total):
    return proposal(key, STOCK, write("stock", revision, available=available, reserved=reserved, total=total))


def balanced(document):
    section = document.section("stock")
    return section is None or section.payload["available"] + section.payload["reserved"] == section.payload["total"]


BALANCED = Invariant("stock.balanced", "available + reserved = total", balanced)


def service(store=None, **options):
    return SharedStateService(store or MemoryStateStore(), state_id=STATE, ownership=OWNERS, invariants=[BALANCED],
                              **options)


def section(name, owner, revision, **payload):
    return Section(name=name, owner=owner, revision=revision, payload=payload, payload_digest=canonical_digest(payload))


class FlakyBackup:
    """A backup that can be made unreachable, standing in for a persistence layer outage."""

    def __init__(self, inner):
        self.inner, self.available = inner, True

    def _check(self):
        if not self.available:
            raise ConnectionError("synthetic outage")

    def head(self, state_id):
        self._check()
        return self.inner.head(state_id)

    def put(self, document, at):
        self._check()
        return self.inner.put(document, at)

    def latest(self, state_id):
        self._check()
        return self.inner.latest(state_id)


class RacingStore:
    """Lets a competing writer commit just before the first commit, as a second process would."""

    def __init__(self, inner, competitor):
        self.inner, self.competitor = inner, competitor

    def load(self):
        return self.inner.load()

    def commit(self, document, *, expected_version):
        if self.competitor is not None:
            compete, self.competitor = self.competitor, None
            compete()
        self.inner.commit(document, expected_version=expected_version)


class Contracts(unittest.TestCase):
    def test_every_field_is_described_and_every_status_has_a_meaning(self):
        self.assertEqual(len(SS.CONTRACTS), 8)
        for model in SS.CONTRACTS:
            self.assertTrue((model.__doc__ or "").strip(), model.__name__)
            for name, field in model.model_fields.items():
                self.assertTrue(field.description, f"{model.__name__}.{name}")
        self.assertEqual(tuple(SS.RECEIPT_STATUS_MEANINGS), get_args(ReceiptStatus))
        self.assertEqual(SS.TENSOR_CONTRACTS, ())

    def test_document_rules(self):
        a, b = section("a", STOCK, 1, x=1), section("b", STOCK, 1, x=2)
        valid = SharedStateDocument(state_id=STATE, version=1, committed_at=NOW, sections=(a, b))
        self.assertEqual(valid.revisions(), {"a": 1, "b": 1})
        self.assertIsNone(valid.section("missing"))
        bad = (dict(sections=(b, a)), dict(sections=(a, a)), dict(parent_digest="0" * 64),
               dict(version=2), dict(committed_at=NOW.replace(tzinfo=None)), dict(schema_version="other/v9"),
               dict(surprise=1))
        for change in bad:
            with self.subTest(change=sorted(change)), self.assertRaises(ValidationError):
                SharedStateDocument(**{**dict(state_id=STATE, version=1, committed_at=NOW, sections=(a, b)), **change})
        with self.assertRaises(ValidationError):
            Section(name="a", owner=STOCK, revision=1, payload={"x": 1}, payload_digest="0" * 64)

    def test_ledger_rules(self):
        def entry(key, version):
            return SS.LedgerEntry(operation_id=key, intent_digest="1" * 64, participant=STOCK, version=version)
        base = dict(state_id=STATE, version=3, parent_digest="2" * 64, committed_at=NOW)
        SharedStateDocument(ledger=(entry("op-000001", 1), entry("op-000003", 3)), **base)
        for ledger in ((entry("op-000001", 1), entry("op-000001", 2)), (entry("op-000002", 2), entry("op-000001", 1)),
                       (entry("op-000004", 4),)):
            with self.assertRaises(ValidationError):
                SharedStateDocument(ledger=ledger, **base)

    def test_digest_names_content_not_spelling(self):
        one = SharedStateDocument(state_id=STATE, version=1, committed_at=NOW, sections=(section("a", STOCK, 1, x=1, y=2),))
        elsewhere = NOW.astimezone(timezone(timedelta(hours=-8)))
        two = SharedStateDocument(state_id=STATE, version=1, committed_at=elsewhere,
                                  sections=(section("a", STOCK, 1, y=2, x=1),))
        self.assertEqual(one.digest(), two.digest())
        self.assertEqual(SharedStateDocument.model_validate_json(one.model_dump_json()).digest(), one.digest())
        three = SharedStateDocument(state_id=STATE, version=1, committed_at=NOW, sections=(section("a", STOCK, 1, x=1, y=3),))
        self.assertNotEqual(one.digest(), three.digest())

    def test_proposal_rules_and_intent_digest(self):
        with self.assertRaises(ValidationError):
            proposal("op-000001", STOCK, write("stock", 0, x=1), write("stock", 0, x=2))
        with self.assertRaises(ValidationError):
            proposal("op-000001", STOCK)
        with self.assertRaises(ValidationError):
            write("stock", 0, x=float("nan"))
        one = proposal("op-000001", STOCK, write("stock", 0, x=1), write("notes", 0, y=2))
        same = proposal("op-000002", STOCK, write("notes", 0, y=2), write("stock", 0, x=1))
        self.assertEqual(one.intent_digest(), same.intent_digest())
        for other in (proposal("op-000001", STOCK, write("stock", 1, x=1), write("notes", 0, y=2)),
                      proposal("op-000001", STOCK, write("stock", 0, x=9), write("notes", 0, y=2)),
                      proposal("op-000001", LABELS, write("stock", 0, x=1), write("notes", 0, y=2))):
            self.assertNotEqual(one.intent_digest(), other.intent_digest())

    def test_design_page_example_runs(self):
        result = doctest.testfile(str(ROOT / "docs" / "architecture" / "SHARED_STATE.md"), module_relative=False)
        self.assertGreater(result.attempted, 0)
        self.assertEqual(result.failed, 0)


class Invariants(unittest.TestCase):
    """Valid state: individually reasonable writes must not add up to a state that should not exist."""

    def test_a_write_that_breaks_the_relationship_is_refused_and_changes_nothing(self):
        svc = service()
        self.assertEqual(svc.submit(stock("op-000001", 0, 41, 11, 52), NOW).status, "applied")
        refused = svc.submit(stock("op-000002", 1, 41, 17, 52), NOW)
        self.assertEqual((refused.status, refused.violations, refused.document_version), ("invariant_violation", ("stock.balanced",), 1))
        self.assertEqual(svc.read().section("stock").payload, {"available": 41, "reserved": 11, "total": 52})

    def test_a_rule_that_cannot_be_evaluated_is_not_satisfied(self):
        def explode(state):
            raise KeyError("missing")
        rules = InvariantSet([Invariant("a", "raises", explode), Invariant("b", "returns nothing", lambda s: None),
                              Invariant("c", "holds", lambda s: True)])
        self.assertEqual(rules.ids(), ("a", "b", "c"))
        self.assertEqual(rules.violations(object()), ("a", "b"))
        with self.assertRaises(ValueError):
            InvariantSet([Invariant("a", "", bool), Invariant("a", "", bool)])

    def test_the_size_budget_is_an_invariant(self):
        svc = service(max_document_bytes=600)
        self.assertEqual(svc.submit(stock("op-000001", 0, 1, 1, 2), NOW).status, "applied")
        big = proposal("op-000002", STOCK, write("notes", 0, text="x" * 600))
        self.assertEqual(svc.submit(big, NOW).violations, ("state.size_budget",))
        with self.assertRaises(ValueError):
            SS.size_budget(0)


class Idempotency(unittest.TestCase):
    """One intended effect: 'once' arrives twice whenever a reply is lost."""

    def test_a_retry_after_a_lost_reply_is_answered_not_applied(self):
        svc = service()
        intent = stock("op-000001", 0, 41, 11, 52)
        first, again = svc.submit(intent, NOW), svc.submit(intent, NOW + timedelta(minutes=5))
        self.assertEqual((first.status, again.status, again.document_version), ("applied", "replayed", 1))
        document = svc.read()
        self.assertEqual((document.version, len(document.ledger), document.committed_at), (1, 1, NOW))

    def test_the_same_key_cannot_carry_a_different_intent(self):
        svc = service()
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        self.assertEqual(svc.submit(stock("op-000001", 1, 40, 12, 52), NOW).status, "key_reuse")
        self.assertEqual(svc.read().version, 1)

    def test_a_retry_older_than_the_ledger_window_is_stale_and_never_applied_twice(self):
        svc = service(ledger_window=1)
        first = stock("op-000001", 0, 41, 11, 52)
        svc.submit(first, NOW)
        svc.submit(stock("op-000002", 1, 40, 12, 52), NOW)
        self.assertEqual([e.operation_id for e in svc.read().ledger], ["op-000002"])
        late = svc.submit(first, NOW)
        self.assertEqual((late.status, late.sections, svc.read().version), ("stale", ("stock",), 2))

    def test_ledger_is_bounded_and_immutable(self):
        empty = IdempotencyLedger(window=2)
        one = empty.record("k1", "f1", 1)
        three = one.record("k2", "f2", 2).record("k3", "f3", 3)
        self.assertEqual((empty.entries, len(one.entries)), ((), 1))
        self.assertEqual([k for k, _, _ in three.entries], ["k2", "k3"])
        self.assertEqual(three.decide("k1", "f1").kind, "new")
        self.assertEqual((three.decide("k3", "f3").kind, three.decide("k3", "f3").result), ("replay", 3))
        self.assertEqual((three.decide("k3", "other").kind, three.decide("k3", "other").result), ("key_reuse", None))
        with self.assertRaises(ValueError):
            three.record("k3", "f3", 4)
        with self.assertRaises(ValueError):
            IdempotencyLedger([("k", "f", 1), ("k", "g", 2)], window=5)
        for window in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                IdempotencyLedger(window=window)


class Atomicity(unittest.TestCase):
    """Coherent transition: the bug lives between two successful steps."""

    def test_a_proposal_with_several_writes_applies_whole_or_not_at_all(self):
        svc = service()
        svc.submit(proposal("op-000001", STOCK, write("stock", 0, available=1, reserved=1, total=2), write("notes", 0, text="a")), NOW)
        before = svc.read()
        half = proposal("op-000002", STOCK, write("stock", 1, available=2, reserved=0, total=2), write("notes", 7, text="b"))
        refused = svc.submit(half, NOW)
        self.assertEqual((refused.status, refused.sections), ("stale", ("notes",)))
        self.assertEqual(svc.read().digest(), before.digest())
        whole = proposal("op-000003", STOCK, write("stock", 1, available=2, reserved=0, total=2), write("notes", 1, text="b"))
        self.assertEqual(svc.submit(whole, NOW).document_version, 2)
        self.assertEqual(svc.read().revisions(), {"notes": 2, "stock": 2})

    def test_a_failed_commit_leaves_the_previous_document(self):
        store = MemoryStateStore()
        service(store).submit(stock("op-000001", 0, 41, 11, 52), NOW)

        class FailingStore:
            load = staticmethod(store.load)

            def commit(self, document, *, expected_version):
                raise OSError("disk full")

        with self.assertRaises(OSError):
            service(FailingStore()).submit(stock("op-000002", 1, 40, 12, 52), NOW)
        self.assertEqual(store.load().version, 1)

    def test_transition_never_touches_the_current_value(self):
        positive = InvariantSet([Invariant("sum.positive", "", lambda xs: sum(xs) > 0)])
        current = (1, 2)
        self.assertEqual(transition(current, (lambda xs: xs + (3,), lambda xs: xs + (4,)), positive), (1, 2, 3, 4))

        def fails(xs):
            raise RuntimeError("second step fails")
        with self.assertRaises(RuntimeError):
            transition(current, (lambda xs: xs + (3,), fails), positive)
        with self.assertRaises(TransitionRefused) as refused:
            transition(current, (lambda xs: xs + (-9,),), positive)
        self.assertEqual((refused.exception.violations, current), (("sum.positive",), (1, 2)))


class OptimisticConcurrency(unittest.TestCase):
    """Decisions based on current state: last write wins is still data loss."""

    def test_a_write_based_on_an_old_read_is_refused_not_merged(self):
        svc = service()
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        self.assertEqual(svc.submit(stock("op-000002", 1, 40, 12, 52), NOW).status, "applied")
        late = svc.submit(stock("op-000003", 1, 30, 22, 52), NOW)
        self.assertEqual((late.status, late.sections, late.document_version), ("stale", ("stock",), 2))
        self.assertEqual(svc.read().section("stock").payload["available"], 40)

    def test_owners_of_different_sections_do_not_conflict(self):
        svc = service()
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        self.assertEqual(svc.submit(proposal("op-000002", LABELS, write("labels", 0, tag="a")), NOW).status, "applied")
        self.assertEqual(svc.submit(stock("op-000003", 1, 40, 12, 52), NOW).status, "applied")
        self.assertEqual(svc.read().revisions(), {"labels": 1, "stock": 2})

    def test_a_commit_race_is_judged_again_against_fresh_state(self):
        for competitor, expected in ((proposal("op-000009", LABELS, write("labels", 0, tag="a")), "applied"),
                                     (stock("op-000009", 1, 30, 22, 52), "stale")):
            with self.subTest(expected=expected):
                store = MemoryStateStore()
                other = service(store)
                other.submit(stock("op-000001", 0, 41, 11, 52), NOW)
                racing = service(RacingStore(store, lambda: other.submit(competitor, NOW)))
                receipt = racing.submit(stock("op-000002", 1, 40, 12, 52), NOW)
                self.assertEqual(receipt.status, expected)
                self.assertEqual(store.load().version, 3 if expected == "applied" else 2)

    def test_persistent_contention_is_reported_not_forced(self):
        class BusyStore:
            calls = 0

            def load(self):
                return None

            def commit(self, document, *, expected_version):
                BusyStore.calls += 1
                raise StaleDocument("always busy")

        receipt = service(BusyStore(), max_commit_attempts=2).submit(stock("op-000001", 0, 1, 1, 2), NOW)
        self.assertEqual((receipt.status, BusyStore.calls), ("overloaded", 2))
        with self.assertRaises(ValueError):
            service(max_commit_attempts=0)

    def test_stale_names(self):
        self.assertEqual(stale_names({"a": 2, "b": 1}, {"a": 2, "b": 1}), ())
        self.assertEqual(stale_names({"a": 2}, {"b": 0, "a": 1, "c": 3}), ("a", "c"))


class Backpressure(unittest.TestCase):
    """Bounded obligations: 'process it later' stops working when later never catches up."""

    def test_writes_stop_when_the_backup_falls_behind_its_bound(self):
        backup = FlakyBackup(MemoryStateBackup())
        backup.available = False
        svc = service(backup=backup, max_unbacked_versions=2)
        first = stock("op-000001", 0, 41, 11, 52)
        self.assertEqual([svc.submit(first, NOW).backed_up, svc.submit(stock("op-000002", 1, 40, 12, 52), NOW).status],
                         [False, "applied"])
        third = stock("op-000003", 2, 39, 13, 52)
        held = svc.submit(third, NOW)
        self.assertEqual((held.status, held.document_version, svc.read().version), ("overloaded", 2, 2))
        self.assertEqual(svc.submit(first, NOW).status, "replayed")
        with self.assertRaises(ConnectionError):
            svc.back_up(NOW)
        backup.available = True
        self.assertEqual((svc.back_up(NOW).stored, svc.back_up(NOW).stored), (True, False))
        admitted = svc.submit(third, NOW)
        self.assertEqual((admitted.status, admitted.backed_up, backup.head(STATE).version), ("applied", True, 3))

    def test_a_backup_that_caught_up_elsewhere_is_noticed_before_refusing(self):
        store, backup = MemoryStateStore(), MemoryStateBackup()
        flaky = FlakyBackup(backup)
        flaky.available = False
        svc = service(store, backup=flaky, max_unbacked_versions=1)
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        self.assertEqual(svc.submit(stock("op-000002", 1, 40, 12, 52), NOW).status, "overloaded")
        flaky.available = True
        backup.put(store.load(), NOW)
        self.assertEqual(svc.submit(stock("op-000002", 1, 40, 12, 52), NOW).status, "applied")

    def test_write_through_keeps_the_backup_current(self):
        backup = MemoryStateBackup()
        svc = service(backup=backup, max_unbacked_versions=1)
        receipts = [svc.submit(stock(f"op-00000{n}", n - 1, 40 + n, 12 - n, 52), NOW) for n in (1, 2, 3)]
        self.assertEqual([(r.status, r.backed_up) for r in receipts], [("applied", True)] * 3)
        head = backup.head(STATE)
        self.assertEqual((head.version, head.sequence, head.digest), (3, 3, svc.read().digest()))
        self.assertTrue(svc.submit(stock("op-000001", 0, 41, 11, 52), NOW).backed_up)

    def test_the_bound_and_the_backup_come_together(self):
        for options in (dict(backup=MemoryStateBackup()), dict(max_unbacked_versions=1),
                        dict(backup=MemoryStateBackup(), max_unbacked_versions=0)):
            with self.assertRaises(ValueError):
                service(**options)
        for call in (service().back_up, service().reconcile, service().restore):
            with self.assertRaises(ValueError):
                call(NOW) if call.__name__ == "back_up" else call()
        self.assertIsNone(service(backup=MemoryStateBackup(), max_unbacked_versions=1).back_up(NOW))

    def test_bounded_inbox_refuses_instead_of_dropping_or_blocking(self):
        inbox = BoundedInbox(2, key=lambda item: item[0])
        self.assertEqual([inbox.offer(("a", 1)).admitted, inbox.offer(("b", 2)).admitted], [True, True])
        again, full = inbox.offer(("a", 1)), inbox.offer(("c", 3))
        self.assertEqual((again.admitted, again.depth, full.admitted, full.depth, full.capacity, len(inbox)), (True, 2, False, 2, 2, 2))
        self.assertEqual(inbox.take(1), (("a", 1),))
        self.assertTrue(inbox.offer(("c", 3)).admitted)
        self.assertEqual((inbox.take(5), len(inbox)), ((("b", 2), ("c", 3)), 0))
        for bad in (0, -1, True):
            with self.assertRaises(ValueError):
                BoundedInbox(bad, key=str)
            with self.assertRaises(ValueError):
                inbox.take(bad)
        self.assertEqual((admit(0, 1).admitted, admit(1, 1).admitted), (True, False))
        with self.assertRaises(ValueError):
            admit(-1, 1)


class StateOwnership(unittest.TestCase):
    """Authoritative truth: two copies can both look right and still make the system wrong."""

    def test_only_the_owner_of_a_section_writes_it(self):
        svc = service()
        foreign = svc.submit(proposal("op-000001", LABELS, write("stock", 0, available=1, reserved=1, total=2)), NOW)
        unknown = svc.submit(proposal("op-000002", STOCK, write("ghost", 0, x=1), write("stock", 0, available=1, reserved=1, total=2)), NOW)
        self.assertEqual((foreign.status, foreign.sections, unknown.status, unknown.sections),
                         ("not_owner", ("stock",), "not_owner", ("ghost",)))
        self.assertIsNone(svc.read())
        self.assertEqual((OWNERS.owner_of("stock"), OWNERS.owner_of("ghost"), OWNERS.owned_by(STOCK)), (STOCK, None, ("notes", "stock")))
        for bad in ({"": STOCK}, {"stock": ""}, {"stock": 1}):
            with self.assertRaises(ValueError):
                OwnershipMap(bad)

    def test_copies_follow_and_never_lead(self):
        self.assertEqual([compare_copy(*case) for case in ((0, 0, True), (0, 3, True), (3, 3, True), (3, 1, True),
                                                           (3, 3, False), (3, 2, False), (3, 4, True))],
                         ["empty", "authority_missing", "in_sync", "copy_behind", "diverged", "diverged", "diverged"])

    def test_reconcile_and_restore(self):
        backup = FlakyBackup(MemoryStateBackup())
        svc = service(backup=backup, max_unbacked_versions=3)
        self.assertEqual(svc.reconcile().status, "empty")
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        self.assertEqual(svc.reconcile().status, "in_sync")
        backup.available = False
        svc.submit(stock("op-000002", 1, 40, 12, 52), NOW)
        svc.submit(stock("op-000003", 2, 39, 13, 52), NOW)
        backup.available = True
        behind = svc.reconcile()
        self.assertEqual((behind.status, behind.store_version, behind.backup_version, behind.unbacked_versions),
                         ("copy_behind", 3, 1, 2))
        svc.back_up(NOW)
        with self.assertRaises(StateDiverged):
            svc.restore()
        lost = service(MemoryStateStore(), backup=backup, max_unbacked_versions=3)
        self.assertEqual(lost.reconcile().status, "authority_missing")
        self.assertEqual((lost.restore().version, lost.reconcile().status, lost.read().digest()), (3, "in_sync", svc.read().digest()))
        self.assertEqual(lost.submit(stock("op-000004", 3, 38, 14, 52), NOW).document_version, 4)
        with self.assertRaises(ValueError):
            service(MemoryStateStore(), backup=MemoryStateBackup(), max_unbacked_versions=1).restore()

    def test_a_copy_that_differs_or_leads_is_a_divergence_nobody_resolves_silently(self):
        backup = MemoryStateBackup()
        service(backup=backup, max_unbacked_versions=1).submit(stock("op-000001", 0, 41, 11, 52), NOW)
        other_store = MemoryStateStore()
        service(other_store).submit(stock("op-000001", 0, 9, 9, 18), NOW)
        forked = service(other_store, backup=backup, max_unbacked_versions=1)
        # same version, different content: the copy is not a copy of this store
        self.assertEqual(forked.reconcile().status, "diverged")
        with self.assertRaises(StateDiverged):
            forked.back_up(NOW)
        # the store stays the authority, so one more write is taken; the copy refuses it and the bound then holds
        unbacked = forked.submit(stock("op-000002", 1, 8, 10, 18), NOW)
        self.assertEqual((unbacked.status, unbacked.backed_up), ("applied", False))
        self.assertEqual(forked.submit(stock("op-000003", 2, 7, 11, 18), NOW).status, "overloaded")
        # one version behind, but not holding the parent of the store's head: still diverged, never "behind"
        report = forked.reconcile()
        self.assertEqual((report.status, report.store_version, report.backup_version, report.unbacked_versions),
                         ("diverged", 2, 1, 1))
        self.assertEqual(backup.head(STATE).digest, backup.latest(STATE).digest())
        self.assertNotEqual(backup.head(STATE).digest, other_store.load().parent_digest)
        # a copy ahead of an empty store: refuse to start a second history beside it
        ahead = service(MemoryStateStore(), backup=backup, max_unbacked_versions=1)
        with self.assertRaises(StateDiverged):
            ahead.submit(stock("op-000005", 0, 1, 1, 2), NOW)

    def test_a_copy_moves_forward_only_along_the_authoritys_history(self):
        store = MemoryStateStore()
        svc = service(store)
        versions = []
        for n in (1, 2, 3, 4):
            svc.submit(stock(f"op-00000{n}", n - 1, 40 + n, 12 - n, 52), NOW)
            versions.append(store.load())
        v1, v2, v3, v4 = versions
        self.assertTrue(SS.check_copy(None, v1) and SS.check_copy(v1, v2) and SS.check_copy(v1, v4))
        self.assertFalse(SS.check_copy(v2, v2))
        stranger = SharedStateDocument(state_id=UUID(int=8), version=3, parent_digest=v2.digest(), committed_at=NOW)
        fork = SharedStateDocument(state_id=STATE, version=3, parent_digest="0" * 64, committed_at=NOW)
        for held, document in ((v3, v2), (v3, fork), (v2, fork), (v2, stranger)):
            with self.assertRaises(StateDiverged):
                SS.check_copy(held, document)
        backup = MemoryStateBackup()
        self.assertEqual([backup.put(v, NOW).sequence for v in (v1, v2, v4)], [1, 2, 3])
        self.assertEqual((backup.put(v4, NOW).stored, backup.head(STATE).version), (False, 4))
        self.assertIsNone(backup.head(UUID(int=8)))
        self.assertIsNone(backup.latest(UUID(int=8)))

    def test_a_store_that_holds_another_state_is_refused(self):
        store = MemoryStateStore()
        service(store).submit(stock("op-000001", 0, 41, 11, 52), NOW)
        stranger = SharedStateService(store, state_id=UUID(int=8), ownership=OWNERS)
        with self.assertRaises(StateDiverged):
            stranger.read()


class Immutability(unittest.TestCase):
    """Stable observation: a frozen model is frozen only at the top."""

    def test_holders_never_share_a_mutable_structure(self):
        svc = service()
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        mine, yours = svc.read(), svc.read()
        mine.sections[0].payload["available"] = 0  # possible: frozen is shallow
        self.assertEqual((yours.section("stock").payload["available"], svc.read().section("stock").payload["available"]), (41, 41))
        with self.assertRaises(ValidationError):
            mine.version = 9

    def test_a_document_changed_after_it_was_built_cannot_be_stored(self):
        store = MemoryStateStore()
        svc = service(store)
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        held = store.load()
        tampered = SharedStateDocument(state_id=STATE, version=2, parent_digest=held.digest(), committed_at=NOW,
                                       sections=(section("stock", STOCK, 2, available=40, reserved=12, total=52),), ledger=held.ledger)
        tampered.sections[0].payload["reserved"] = 99
        with self.assertRaises(CorruptState):
            store.commit(tampered, expected_version=1)
        self.assertEqual(store.load().digest(), held.digest())
        with self.assertRaises(CorruptState):
            MemoryStateBackup().put(tampered, NOW)

    def test_a_proposal_does_not_alias_the_callers_data(self):
        raw = {"nested": {"items": [1, 2]}}
        change = SectionWrite(section="notes", expected_revision=0, payload=raw)
        raw["nested"]["items"].append(3)
        self.assertEqual(change.payload, {"nested": {"items": [1, 2]}})

    def test_snapshot_is_bytes_all_the_way_down(self):
        snapshot = Snapshot.of({"b": [1, {"c": None}], "a": "x"})
        self.assertEqual(snapshot.payload, b'{"a":"x","b":[1,{"c":null}]}')
        first, second = snapshot.value(), snapshot.value()
        first["b"].append(2)
        self.assertEqual((second, snapshot.value()), ({"a": "x", "b": [1, {"c": None}]},) * 2)
        with self.assertRaises(TypeError):
            Snapshot(bytearray(b"{}"), canonical_digest({}))
        with self.assertRaises(ValueError):
            Snapshot(b"{}", "0" * 64).value()
        with self.assertRaises(ValueError):
            canonical_bytes({"x": float("inf")})
        with self.assertRaises(Exception):
            snapshot.payload = b"{}"


class StructuredConcurrency(unittest.TestCase):
    """Bounded lifetime of work: the request ended; its work must not carry on."""

    def test_nothing_is_written_after_the_scope_ended(self):
        svc = service()
        cancelled = WorkScope("session")
        cancelled.cancel("tab closed")
        expired = WorkScope("session", deadline=NOW)
        live = WorkScope("session", deadline=NOW + timedelta(minutes=5))
        intent = stock("op-000001", 0, 41, 11, 52)
        self.assertEqual([svc.submit(intent, NOW, scope=s).status for s in (cancelled, expired)], ["scope_closed"] * 2)
        self.assertIsNone(svc.read())
        self.assertEqual(svc.submit(intent, NOW, scope=live).status, "applied")
        self.assertEqual(svc.submit(intent, NOW + timedelta(minutes=5), scope=live).status, "scope_closed")
        with self.assertRaises(ValueError):
            svc.submit(intent, NOW.replace(tzinfo=None))

    def test_children_end_with_their_parent(self):
        parent = WorkScope("request")
        fetch, compute = parent.child("fetch"), parent.child("compute", deadline=NOW + timedelta(seconds=1))
        self.assertTrue(fetch.is_open(NOW) and compute.is_open(NOW))
        self.assertFalse(compute.is_open(NOW + timedelta(seconds=1)))
        report = parent.close()
        self.assertEqual((report.outcome, report.reason, report.abandoned), ("completed", None, ("fetch", "compute")))
        self.assertFalse(fetch.is_open(NOW) or parent.is_open(NOW))
        self.assertEqual(parent.close().abandoned, ())
        for late in (lambda: parent.child("late"), lambda: parent.hand_off("x"), lambda: fetch.require_open(NOW)):
            with self.assertRaises(ScopeClosed):
                late()
        with self.assertRaises(ValueError):
            WorkScope("naive", deadline=NOW.replace(tzinfo=None))

    def test_cancellation_reaches_every_descendant_and_failures_cancel(self):
        root = WorkScope("root")
        leaf = root.child("mid").child("leaf")
        root.cancel("shutdown")
        root.cancel("ignored second reason")
        self.assertFalse(leaf.is_open(NOW))
        self.assertEqual((root.close().outcome, root.close().reason), ("cancelled", "shutdown"))
        with self.assertRaises(RuntimeError), WorkScope("failing") as failing:
            orphan = failing.child("orphan")
            raise RuntimeError("boom")
        self.assertEqual((failing.close().reason, orphan.is_open(NOW)), ("failed", False))
        with WorkScope("fine") as fine:
            pass
        self.assertEqual(fine.close().outcome, "completed")

    def test_exchange_is_bounded_and_hands_off_the_backup_it_could_not_make(self):
        backup = FlakyBackup(MemoryStateBackup())
        backup.available = False
        svc = service(backup=backup, max_unbacked_versions=5)
        channel = MemoryChannel(STOCK, capacity=3)
        offers = [channel.offer(p) for p in (stock("op-000001", 0, 41, 11, 52),
                                             proposal("op-000002", STOCK, write("notes", 0, text="a")),
                                             proposal("op-000003", LABELS, write("labels", 0, tag="a")),
                                             proposal("op-000004", STOCK, write("notes", 1, text="b")))]
        self.assertEqual([a.admitted for a in offers], [True, True, True, False])
        with WorkScope("sync", deadline=NOW + timedelta(seconds=30)) as scope:
            receipts = exchange(svc, channel, NOW, scope=scope)
        self.assertEqual([(r.status, r.sections) for r in receipts],
                         [("applied", ()), ("applied", ()), ("not_owner", ("labels",))])
        self.assertEqual((channel.document.version, len(channel.receipts), len(channel)), (2, 3, 0))
        self.assertEqual(scope.close().handoffs, (f"backup:{STATE}:2",))
        with WorkScope("no backup") as plain:
            exchange(service(), channel, NOW, scope=plain)
        self.assertEqual(plain.close().handoffs, ())

    def test_no_exchange_starts_in_a_closed_scope_and_a_lost_reply_is_safe_to_repeat(self):
        svc = service()
        channel = MemoryChannel(STOCK)
        channel.offer(stock("op-000001", 0, 41, 11, 52))
        closed = WorkScope("closed")
        closed.close()
        with self.assertRaises(ScopeClosed):
            exchange(svc, channel, NOW, scope=closed)
        self.assertEqual(len(channel), 1)

        class LossyChannel(MemoryChannel):
            def push(self, document, receipts):
                raise ConnectionError("reply lost")

        lossy = LossyChannel(STOCK)
        lossy.offer(stock("op-000001", 0, 41, 11, 52))
        with self.assertRaises(ConnectionError):
            exchange(svc, lossy, NOW, scope=WorkScope("first try"))
        self.assertEqual([r.status for r in exchange(svc, channel, NOW, scope=WorkScope("retry"))], ["replayed"])
        self.assertEqual(svc.read().version, 1)
        with self.assertRaises(ValueError):
            svc.refuse(stock("op-000001", 0, 41, 11, 52), "applied")


class Adapters(unittest.TestCase):
    """The JSON file store on a temporary directory, and the persistence backup on the in-memory unit of work."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.path = Path(self._dir.name) / "state.json"

    def names(self):
        return sorted(p.name for p in self.path.parent.iterdir())

    def test_file_store_is_plain_json_private_and_shared_between_services(self):
        svc = service(JsonFileStateStore(self.path))
        self.assertIsNone(svc.read())
        self.assertEqual(svc.submit(stock("op-000001", 0, 41, 11, 52), NOW).status, "applied")
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual((raw["version"], raw["sections"][0]["payload"]),
                         (1, {"available": 41, "reserved": 11, "total": 52}))
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        other = service(JsonFileStateStore(self.path))  # a second process reads the same ledger from the file
        self.assertEqual(other.submit(stock("op-000001", 0, 41, 11, 52), NOW).status, "replayed")
        self.assertEqual((other.read().digest(), self.names()), (svc.read().digest(), ["state.json", "state.json.lock"]))

    def test_file_store_compares_and_swaps_between_two_writers(self):
        one, two = JsonFileStateStore(self.path), JsonFileStateStore(self.path)
        service(one).submit(stock("op-000001", 0, 41, 11, 52), NOW)
        held = two.load()
        service(one).submit(stock("op-000002", 1, 40, 12, 52), NOW)
        late = SharedStateDocument(state_id=STATE, version=2, parent_digest=held.digest(), committed_at=NOW,
                                   sections=held.sections, ledger=held.ledger)
        with self.assertRaises(StaleDocument):
            two.commit(late, expected_version=1)
        with self.assertRaises(ValueError):
            two.commit(late, expected_version=2)  # the right number, but not the successor of what is stored
        self.assertEqual((two.load().version, two.load().section("stock").payload["available"]), (2, 40))

    def test_file_store_crash_before_the_rename_keeps_the_old_document(self):
        svc = service(JsonFileStateStore(self.path))
        svc.submit(stock("op-000001", 0, 41, 11, 52), NOW)
        before = self.path.read_bytes()
        with mock.patch("app.infrastructure.shared_state.json_file.os.replace", side_effect=OSError("crash")):
            with self.assertRaises(OSError):
                svc.submit(stock("op-000002", 1, 40, 12, 52), NOW)
        self.assertEqual((self.path.read_bytes(), self.names()), (before, ["state.json", "state.json.lock"]))
        self.assertEqual(svc.submit(stock("op-000002", 1, 40, 12, 52), NOW).status, "applied")

    def test_file_store_held_lock_is_contention_not_corruption(self):
        store = JsonFileStateStore(self.path)
        with store._exclusive():
            waiting = service(JsonFileStateStore(self.path), max_commit_attempts=2)
            receipt = waiting.submit(stock("op-000001", 0, 1, 1, 2), NOW)
        self.assertEqual((receipt.status, store.load()), ("overloaded", None))

    def test_file_store_refuses_corrupt_oversized_and_hand_edited_files(self):
        store = JsonFileStateStore(self.path, max_bytes=2000)
        service(store).submit(stock("op-000001", 0, 41, 11, 52), NOW)
        good = self.path.read_text(encoding="utf-8")
        for bad in ("{not json", good.replace('"available": 41', '"available": 99'), good + " " * 2000):
            self.path.write_text(bad, encoding="utf-8")
            with self.assertRaises(CorruptState) as refused:
                store.load()
            self.assertNotIn("99", str(refused.exception))
        self.path.write_text(good, encoding="utf-8")
        big = proposal("op-000002", STOCK, write("notes", 0, text="x" * 3000))
        receipt = service(store).submit(big, NOW)
        self.assertEqual((receipt.status, receipt.violations, store.load().version),
                         ("invariant_violation", (SS.STORE_BUDGET,), 1))
        for bad in (0, -1, True):
            with self.assertRaises(ValueError):
                JsonFileStateStore(self.path, max_bytes=bad)

    def test_persistence_backup_keeps_history_and_restores_a_lost_file(self):
        uow_factory = build_memory()
        backup = AggregateStateBackup(uow_factory)
        self.assertEqual((backup.head(STATE), backup.latest(STATE)), (None, None))
        svc = service(JsonFileStateStore(self.path), backup=backup, max_unbacked_versions=2)
        receipts = [svc.submit(stock(f"op-00000{n}", n - 1, 40 + n, 12 - n, 52), NOW) for n in (1, 2, 3)]
        self.assertEqual([(r.status, r.backed_up) for r in receipts], [("applied", True)] * 3)
        head = backup.head(STATE)
        self.assertEqual((head.version, head.sequence, head.digest, head.stored), (3, 3, svc.read().digest(), False))
        self.assertEqual((svc.back_up(NOW).stored, svc.reconcile().status), (False, "in_sync"))
        with uow_factory() as uow:
            history = uow.aggregates.history(AGGREGATE_TYPE, STATE)
        self.assertEqual([(r.version, r.schema_version, r.payload["version"]) for r in history],
                         [(n, PAYLOAD_SCHEMA, n) for n in (1, 2, 3)])
        self.path.unlink()
        lost = service(JsonFileStateStore(self.path), backup=backup, max_unbacked_versions=2)
        self.assertEqual(lost.reconcile().status, "authority_missing")
        self.assertEqual((lost.restore().version, lost.reconcile().status), (3, "in_sync"))
        self.assertEqual(lost.submit(stock("op-000004", 3, 44, 8, 52), NOW).document_version, 4)

    def test_persistence_backup_refuses_divergence_tampering_and_corrupt_records(self):
        uow_factory = build_memory()
        backup = AggregateStateBackup(uow_factory)
        store = MemoryStateStore()
        service(store).submit(stock("op-000001", 0, 41, 11, 52), NOW)
        v1 = store.load()
        self.assertEqual((backup.put(v1, NOW).stored, backup.put(v1, NOW).stored), (True, False))
        fork = SharedStateDocument(state_id=STATE, version=2, parent_digest="0" * 64, committed_at=NOW)
        with self.assertRaises(StateDiverged):
            backup.put(fork, NOW)
        tampered = store.load()
        tampered.sections[0].payload["reserved"] = 99
        with self.assertRaises(CorruptState):
            backup.put(tampered, NOW)
        with uow_factory() as uow:
            record = uow.aggregates.get(AGGREGATE_TYPE, STATE)
            uow.aggregates.save(record.model_copy(update={"payload": {"not": "a document"}}), record.version)
            uow.commit()
        for call in (lambda: backup.head(STATE), lambda: backup.latest(STATE), lambda: backup.put(v1, NOW)):
            with self.assertRaises(CorruptState):
                call()

    def test_reference_generator_renders_every_contract(self):
        spec = importlib.util.spec_from_file_location("gen_shared_state_docs", ROOT / "scripts/gen_shared_state_docs.py")
        generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generator)
        text, schemas = generator.render()
        self.assertEqual(sorted(schemas), sorted(model.__name__ for model in SS.CONTRACTS))
        for name, body in schemas.items():
            self.assertIn("## `" + name + "`", text)
            self.assertEqual(json.loads(body)["title"], name)
        self.assertTrue(text.isascii() and all(body.isascii() for body in schemas.values()))


class Layering(unittest.TestCase):
    def test_application_slice_is_pure(self):
        files = py_files("application/shared_state")
        self.assertTrue(files)
        for f in files:
            mods = imports(f)
            roots = {m.split(".")[0] for m in mods}
            self.assertFalse(roots & HEAVY, f.name)
            self.assertFalse(roots & {"os", "pathlib", "fcntl", "tempfile", "shutil", "socket", "sqlite3", "threading"}, f.name)
            self.assertFalse({m for m in mods if m.startswith(("app.infrastructure", "app.interfaces", "app.domain"))}, f.name)
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("arbitrary_types_allowed", text, f.name)

    def test_safeguards_import_no_slice_so_they_can_move_to_common(self):
        path = ROOT / "src" / "app" / "application" / "shared_state" / "safeguards.py"
        self.assertFalse({m for m in imports(path) if m.startswith(("app.", "pydantic"))})
        self.assertEqual([concept for concept, _, _ in SS.SAFEGUARDS],
                         ["invariants", "idempotency", "atomicity", "optimistic concurrency", "backpressure",
                          "state ownership", "immutability", "structured concurrency"])
        for _, _, names in SS.SAFEGUARDS:
            for name in names:
                self.assertTrue(hasattr(SS, name), name)

    def test_adapters_are_pure_python_and_only_they_touch_files(self):
        files = py_files("infrastructure/shared_state")
        self.assertTrue(files)
        for f in files:
            mods = imports(f)
            self.assertFalse({m for m in mods if m.split(".")[0] in HEAVY}, f.name)
            self.assertFalse({m for m in mods if m.startswith("app.interfaces")}, f.name)
        self.assertIn("os", imports(ROOT / "src/app/infrastructure/shared_state/json_file.py"))

    def test_new_paths_are_on_the_release_allowlist(self):
        spec = importlib.util.spec_from_file_location("release_checks", ROOT / "scripts/check_release.py")
        checks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checks)
        for path in ("src/app/application/shared_state/safeguards.py", "src/app/infrastructure/shared_state/json_file.py",
                     "docs/architecture/SHARED_STATE.md", "docs/architecture/FAILURE_SEMANTICS.md",
                     "docs/contracts/SHARED_STATE_CONTRACTS.md", "docs/contracts/schemas/shared_state/Proposal.schema.json",
                     "scripts/gen_shared_state_docs.py", "tests/test_shared_state.py"):
            self.assertTrue(checks.allowed(path), path)
        self.assertFalse(checks.allowed("src/app/infrastructure/shared_state/state.json"))


if __name__ == "__main__":
    unittest.main()
