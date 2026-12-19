"""Acceptance tests for docs/architecture/PROJECT_LINK.md. Synthetic values only."""
import ast
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from app.application.project_link import (CONTRACTS, BindingDecision, ComparisonMap, ComparisonPair,
                                          CompletionEntry, CompletionMap, CompletionMapReview, DelegatedList,
                                          Delegate, MemberBinding, ObservedValue, ProjectLink, Refused,
                                          SourceObservation, accept_observation, apply_delegated_list, arc_turns,
                                          compare_completion, compare_dates, decide, propose, read_completion,
                                          reconcile, registry_violations, require_digest)
from app.domain.shared.identity import ExternalReference

T0 = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
PROJECT, OTHER_PROJECT = UUID(int=1), UUID(int=2)
DIGEST = "0" * 64


def delegated(*handles, version=1, project_ids=(PROJECT,)):
    return DelegatedList(list_id="list.synthetic", version=version, delegates=tuple(
        Delegate(handle=h, project_ids=project_ids, valid_from=T0 - timedelta(days=1)) for h in handles))


def link(key="key-0001", link_id=UUID(int=10), project_id=PROJECT):
    return ProjectLink(link_id=link_id, project_id=project_id, project_version=3, project_digest=DIGEST,
                       key=ExternalReference(namespace="records.synthetic", key=key))


def decision(dlist, outcome="confirmed", delegate="person.a", n=100, at=T0):
    return BindingDecision(decision_id=UUID(int=n), outcome=outcome, delegate=delegate, list_version=dlist.version,
                           list_digest=dlist.digest(), evidence_ids=(UUID(int=n + 1),), decided_at=at)


def confirmed(work_item="item.a", role="primary", dlist=None, base=None, n=100):
    dlist = dlist or delegated("person.a")
    base = propose(base or link(), work_item=work_item, role=role, suggested_by="key_match")
    return decide(base, work_item=work_item, decision=decision(dlist, n=n), delegated_list=dlist), dlist


def completion_map(reviewed=True, extra=()):
    entries = (CompletionEntry(source="work", scope="scope.a", status="Open", order=0, fraction="0"),
               CompletionEntry(source="work", scope="scope.a", status="In Review", order=1, fraction="0.80"),
               CompletionEntry(source="work", scope="scope.a", status="Done", order=2, fraction="1"),
               CompletionEntry(source="work", scope="scope.a", status="On Hold", flag="held", reason="held"),
               CompletionEntry(source="records", scope="project", status="Active", order=0, fraction="0.85"),
               CompletionEntry(source="records", scope="project", status="Late", order=1, fraction="0.86")) + extra
    proposal = CompletionMap(map_id="map.synthetic", version=1, entries=entries)
    if not reviewed:
        return proposal
    review = CompletionMapReview(reviewer="person.coordinator", reviewed_at=T0,
                                 reviewed_digest=proposal.content_digest())
    return CompletionMap(map_id="map.synthetic", version=1, entries=entries, review=review)


def observation(source, record, status_scope=None, status=None, on=None, updated=T0, observed=T0, missing=None):
    values = []
    if status is not None:
        values.append(ObservedValue(field="status", completion=read_completion(
            completion_map(), source=source, scope=status_scope, status=status)))
    if on is not None:
        values.append(ObservedValue(field="due", on=on))
    if missing is not None:
        values.append(ObservedValue(field="due", missing_reason=missing))
    return SourceObservation(source=source, record=record, source_updated_at=updated, observed_at=observed,
                             checkpoint="checkpoint.1", values=tuple(values))


COMPARISON = ComparisonMap(map_id="pairs.synthetic", version=1, pairs=(
    ComparisonPair(name="status", kind="completion", owner="records", left_source="records", left_field="status",
                   right_source="work", right_field="status"),
    ComparisonPair(name="due", kind="date", owner="records", left_source="records", left_field="due",
                   right_source="work", right_field="due")))


class Contracts(unittest.TestCase):
    def test_every_field_has_a_description(self):
        for contract in CONTRACTS:
            for name, field in contract.model_fields.items():
                self.assertTrue(field.description, f"{contract.__name__}.{name}")

    def test_delegate_scope_window_and_kind(self):
        with self.assertRaises(ValidationError):
            Delegate(handle="person.a", valid_from=T0)
        with self.assertRaises(ValidationError):
            Delegate(handle="person.a", all_projects=True, project_ids=(PROJECT,), valid_from=T0)
        with self.assertRaises(ValidationError):
            Delegate(handle="person.a", all_projects=True, valid_from=T0, valid_until=T0)
        with self.assertRaises(ValidationError):
            Delegate(handle="agent.a", resource_kind="agent", all_projects=True, valid_from=T0)
        with self.assertRaises(ValidationError):
            delegated("person.a", "person.a")

    def test_decision_needs_evidence(self):
        with self.assertRaises(ValidationError):
            BindingDecision(decision_id=UUID(int=1), outcome="confirmed", delegate="person.a", list_version=1,
                            list_digest=DIGEST, evidence_ids=(), decided_at=T0)

    def test_binding_state_matches_its_decision(self):
        with self.assertRaises(ValidationError):
            MemberBinding(work_item="item.a", role="primary", state="confirmed", suggested_by="key_match")
        with self.assertRaises(ValidationError):
            MemberBinding(work_item="item.a", role="primary", state="candidate", suggested_by="key_match",
                          key_state="malformed")

    def test_pinned_digest(self):
        dlist = delegated("person.a")
        require_digest(dlist.digest(), dlist.digest())
        with self.assertRaises(Refused) as refused:
            require_digest(dlist.digest(), DIGEST)
        self.assertEqual(refused.exception.code, "digest_mismatch")


class Bindings(unittest.TestCase):
    def test_key_match_is_a_candidate_never_a_member(self):
        proposed = propose(link(), work_item="item.a", role="primary", suggested_by="key_match")
        self.assertEqual([b.state for b in proposed.bindings], ["candidate"])
        self.assertEqual(proposed.members(), ())
        self.assertIs(propose(proposed, work_item="item.a", role="primary", suggested_by="key_match"), proposed)
        with self.assertRaises(Refused):
            propose(proposed, work_item="item.a", role="implementation", suggested_by="operator")

    def test_confirmation_pins_the_project_and_is_replayable(self):
        member, dlist = confirmed()
        held = member.binding("item.a")
        self.assertEqual((held.state, held.level(), held.project_version, held.project_digest),
                         ("confirmed", "confirmed", 3, DIGEST))
        self.assertIs(decide(member, work_item="item.a", decision=decision(dlist), delegated_list=dlist), member)

    def test_decision_outside_the_delegated_list_is_refused(self):
        base = propose(link(), work_item="item.a", role="primary", suggested_by="key_match")
        dlist = delegated("person.a")
        cases = {
            "absent": (decision(dlist, delegate="person.b"), dlist),
            "out of scope": (decision(delegated("person.a", project_ids=(OTHER_PROJECT,))),
                             delegated("person.a", project_ids=(OTHER_PROJECT,))),
            "out of window": (decision(dlist, at=T0 - timedelta(days=2)), dlist),
        }
        for name, (made, against) in cases.items():
            with self.subTest(name), self.assertRaises(Refused) as refused:
                decide(base, work_item="item.a", decision=made, delegated_list=against)
            self.assertEqual(refused.exception.code, "not_delegated")
        with self.assertRaises(Refused) as refused:
            decide(base, work_item="item.a", decision=decision(dlist), delegated_list=delegated("person.a", version=2))
        self.assertEqual(refused.exception.code, "list_mismatch")
        self.assertEqual([b.state for b in base.bindings], ["candidate"])

    def test_second_primary_duplicate_key_and_second_link_are_refused(self):
        member, dlist = confirmed()
        second = propose(member, work_item="item.b", role="primary", suggested_by="key_match")
        with self.assertRaises(Refused) as refused:
            decide(second, work_item="item.b", decision=decision(dlist, n=200), delegated_list=dlist)
        self.assertEqual(refused.exception.code, "second_primary")
        other = propose(link(key="key-0002", link_id=UUID(int=11)), work_item="item.a", role="implementation",
                        suggested_by="key_match")
        with self.assertRaises(Refused) as refused:
            decide(other, work_item="item.a", decision=decision(dlist, n=300), delegated_list=dlist,
                   other_links=(member,))
        self.assertEqual(refused.exception.code, "bound_elsewhere")
        self.assertEqual(registry_violations((member, link(link_id=UUID(int=12)))), ("duplicate_key",))
        self.assertEqual(registry_violations((member, link(key="key-0002", link_id=UUID(int=11)))), ())

    def test_malformed_key_is_held(self):
        held = propose(link(), work_item="item.a", role="primary", suggested_by="key_match", key_state="malformed",
                       reason="malformed_key")
        dlist = delegated("person.a")
        with self.assertRaises(Refused) as refused:
            decide(held, work_item="item.a", decision=decision(dlist), delegated_list=dlist)
        self.assertEqual(refused.exception.code, "malformed_key")
        self.assertEqual(held.binding("item.a").state, "candidate")

    def test_revocation_lowers_the_level_and_removes_nothing(self):
        both = delegated("person.a", "person.b")
        base = propose(propose(link(), work_item="item.a", role="primary", suggested_by="key_match"),
                       work_item="item.b", role="implementation", suggested_by="key_match")
        base = decide(base, work_item="item.a", decision=decision(both, n=100), delegated_list=both)
        base = decide(base, work_item="item.b", decision=decision(both, delegate="person.b", n=200),
                      delegated_list=both)
        only_b = delegated("person.b", version=2)
        revoked = apply_delegated_list(base, only_b, T0)
        self.assertEqual({b.work_item: b.level() for b in revoked.members()},
                         {"item.a": "confirmed_revoked", "item.b": "confirmed"})
        self.assertEqual(len(revoked.bindings), len(base.bindings))
        self.assertIs(apply_delegated_list(revoked, only_b, T0), revoked)
        restored = decide(revoked, work_item="item.a", decision=decision(only_b, delegate="person.b", n=300),
                          delegated_list=only_b)
        held = restored.binding("item.a")
        self.assertEqual((held.state, len(held.prior_decisions)), ("confirmed", 1))

    def test_reject_and_supersede_keep_history(self):
        member, dlist = confirmed()
        with self.assertRaises(Refused) as refused:
            decide(member, work_item="item.a", decision=decision(dlist, "rejected", n=200), delegated_list=dlist)
        self.assertEqual(refused.exception.code, "use_supersede")
        removed = decide(member, work_item="item.a", decision=decision(dlist, "superseded", n=300),
                         delegated_list=dlist)
        self.assertEqual((removed.members(), removed.bindings[0].state, len(removed.bindings[0].prior_decisions)),
                         ((), "superseded", 1))
        candidate = propose(link(), work_item="item.a", role="primary", suggested_by="key_match")
        rejected = decide(candidate, work_item="item.a", decision=decision(dlist, "rejected"), delegated_list=dlist)
        self.assertEqual(rejected.bindings[0].state, "rejected")
        again = propose(rejected, work_item="item.a", role="primary", suggested_by="operator")
        self.assertEqual([b.state for b in again.bindings], ["rejected", "candidate"])


class Completion(unittest.TestCase):
    def test_map_rules(self):
        for bad in (dict(order=0, fraction="1.2"), dict(order=0, fraction=0.5), dict(fraction="0.5"),
                    dict(order=0, fraction="0.5", reason="held"), dict()):
            with self.subTest(bad), self.assertRaises(ValidationError):
                CompletionEntry(source="work", scope="scope.a", status="X", **bad)
        with self.assertRaises(ValidationError):
            completion_map(extra=(CompletionEntry(source="work", scope="scope.a", status="Late", order=3,
                                                  fraction="0.5"),))
        with self.assertRaises(ValidationError):
            completion_map(extra=(CompletionEntry(source="work", scope="scope.a", status="Open", reason="held"),))

    def test_unreviewed_or_edited_map_is_refused(self):
        with self.assertRaises(Refused) as refused:
            read_completion(completion_map(reviewed=False), source="work", scope="scope.a", status="Open")
        self.assertEqual(refused.exception.code, "unreviewed_map")
        reviewed = completion_map()
        edited = CompletionMap(map_id=reviewed.map_id, version=reviewed.version, review=reviewed.review,
                               entries=reviewed.entries[:-1])
        self.assertTrue(reviewed.is_reviewed())
        self.assertFalse(edited.is_reviewed())

    def test_unknown_is_not_zero(self):
        cmap = completion_map()
        unmapped = read_completion(cmap, source="work", scope="scope.a", status="Brand New")
        held = read_completion(cmap, source="work", scope="scope.a", status="On Hold")
        self.assertEqual((unmapped.fraction, unmapped.reason), (None, "unmapped"))
        self.assertEqual((held.fraction, held.flag, held.reason), (None, "held", "held"))
        self.assertIsNone(arc_turns(unmapped))

    def test_arc_does_not_wrap(self):
        cmap = completion_map()
        empty = arc_turns(read_completion(cmap, source="work", scope="scope.a", status="Open"))
        full = arc_turns(read_completion(cmap, source="work", scope="scope.a", status="Done"))
        self.assertEqual((empty, full), (Decimal(0), Decimal(1)))
        self.assertNotEqual(empty, full)

    def test_five_points_inclusive(self):
        cmap = completion_map()
        work = read_completion(cmap, source="work", scope="scope.a", status="In Review")
        at_bound = read_completion(cmap, source="records", scope="project", status="Active")
        past_bound = read_completion(cmap, source="records", scope="project", status="Late")
        held = read_completion(cmap, source="work", scope="scope.a", status="On Hold")
        self.assertEqual(compare_completion(work, at_bound), "agree")
        self.assertEqual(compare_completion(work, past_bound), "differ")
        self.assertEqual(compare_completion(work, held), "one_side_unknown")

    def test_one_day_of_slack(self):
        day = date(2026, 12, 18)
        self.assertEqual(compare_dates(day, day + timedelta(days=1)), "agree")
        self.assertEqual(compare_dates(day + timedelta(days=1), day), "agree")
        self.assertEqual(compare_dates(day, day + timedelta(days=2)), "differ")
        self.assertEqual(compare_dates(day, None), "one_side_unknown")


class Observations(unittest.TestCase):
    def test_replay_older_and_same_time_drift(self):
        stored = observation("work", "record.a", "scope.a", "In Review")
        self.assertEqual(accept_observation(None, stored), "store")
        self.assertEqual(accept_observation(stored, observation("work", "record.a", "scope.a", "In Review",
                                                                observed=T0 + timedelta(hours=1))), "replay")
        self.assertEqual(accept_observation(stored, observation("work", "record.a", "scope.a", "Done",
                                                                updated=T0 + timedelta(hours=1))), "store")
        for code, incoming in (
                ("older_observation", observation("work", "record.a", "scope.a", "Open",
                                                  updated=T0 - timedelta(hours=1))),
                ("projection_drift", observation("work", "record.a", "scope.a", "Done")),
                ("different_record", observation("work", "record.b", "scope.a", "In Review"))):
            with self.subTest(code), self.assertRaises(Refused) as refused:
                accept_observation(stored, incoming)
            self.assertEqual(refused.exception.code, code)


class Reconciliation(unittest.TestCase):
    def report(self, records, work, member=None, **kwargs):
        member = member or confirmed()[0]
        return reconcile(run_id=UUID(int=500), link=member, work_item="item.a", comparison=COMPARISON,
                         observations=(records, work), at=T0, stale_after=timedelta(hours=6), **kwargs)

    def kinds(self, report):
        return {f.pair: f.kind for f in report.findings}

    def test_each_finding_kind(self):
        day = date(2026, 12, 18)
        records = observation("records", "record.p", "project", "Active", on=day)
        self.assertEqual(self.kinds(self.report(records, observation("work", "record.a", "scope.a", "In Review",
                                                                     on=day + timedelta(days=1)))),
                         {"status": "agree", "due": "agree"})
        late = observation("records", "record.p", "project", "Late", on=day)
        self.assertEqual(self.kinds(self.report(late, observation("work", "record.a", "scope.a", "In Review",
                                                                  on=day + timedelta(days=2)))),
                         {"status": "differ", "due": "differ"})
        unknown = self.report(records, observation("work", "record.a", "scope.a", "On Hold", missing="not_set"))
        self.assertEqual(self.kinds(unknown), {"status": "one_side_unknown", "due": "one_side_unknown"})
        self.assertEqual({f.pair: f.reason for f in unknown.findings}, {"status": "held", "due": "not_set"})

    def test_stale_wins_over_differ(self):
        day = date(2026, 12, 18)
        late = observation("records", "record.p", "project", "Late", on=day, observed=T0 - timedelta(hours=7))
        report = self.report(late, observation("work", "record.a", "scope.a", "In Review", on=day))
        self.assertEqual(self.kinds(report), {"status": "stale", "due": "stale"})

    def test_undeclared_pair_is_never_compared(self):
        records = observation("records", "record.p", "project", "Active")
        work = observation("work", "record.a", "scope.a", "In Review")
        report = self.report(records, work, pairs=("status", "owner"))
        self.assertEqual(self.kinds(report), {"status": "agree", "owner": "not_comparable"})
        self.assertEqual(report.findings[1].reason, "undeclared_pair")

    def test_report_envelope_level_and_opacity(self):
        member, _ = confirmed()
        revoked = apply_delegated_list(member, delegated("person.b", version=2), T0)
        records = observation("records", "record.p", "project", "Active")
        work = observation("work", "record.a", "scope.a", "In Review")
        report = self.report(records, work, member=revoked)
        self.assertEqual((report.level, report.meaning), ("confirmed_revoked", "observation_not_approval"))
        self.assertEqual(report.comparison_digest, COMPARISON.digest())
        self.assertEqual(report.completion_digests, (completion_map().content_digest(),))
        self.assertEqual([f.source for f in report.freshness], ["records", "work"])
        text = report.model_dump_json() + work.model_dump_json()
        for word in ("In Review", "Active", "key-0001"):
            self.assertNotIn(word, text)

    def test_only_members_are_reconciled(self):
        candidate = propose(link(), work_item="item.a", role="primary", suggested_by="key_match")
        with self.assertRaises(Refused) as refused:
            self.report(observation("records", "record.p"), observation("work", "record.a"), member=candidate)
        self.assertEqual(refused.exception.code, "not_a_member")


class Layering(unittest.TestCase):
    def test_application_slice_is_pure(self):
        root = Path(__file__).resolve().parents[1] / "src" / "app" / "application" / "project_link"
        files = sorted(root.glob("*.py"))
        self.assertTrue(files)
        allowed = {"__future__", "datetime", "decimal", "typing", "uuid", "pydantic"}
        for path in files:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    ok = name.split(".")[0] in allowed or name.startswith(("app.application.common",
                                                                           "app.domain."))
                    self.assertTrue(ok, f"{path.name} imports {name}")


if __name__ == "__main__":
    unittest.main()
