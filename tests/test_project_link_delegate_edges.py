"""Synthetic edge cases for delegated binding decisions in PROJECT_LINK.md."""
import unittest
from datetime import timedelta
from uuid import UUID

from app.application.project_link import Delegate, DelegatedList, Refused, apply_delegated_list, decide, propose
from tests.test_project_link import OTHER_PROJECT, PROJECT, T0, confirmed, decision, delegated, link

ITEM = "item.a"


def candidate(base=None):
    return propose(base or link(), work_item=ITEM, role="primary", suggested_by="key_match")


class DelegateEdges(unittest.TestCase):
    def assert_refused_unchanged(self, base, made, dlist, code, **kwargs):
        before = base.model_dump(mode="json")
        with self.assertRaises(Refused) as refused:
            decide(base, work_item=ITEM, decision=made, delegated_list=dlist, **kwargs)
        self.assertEqual(refused.exception.code, code)
        self.assertEqual(base.model_dump(mode="json"), before)

    def test_window_includes_start_excludes_end_for_every_outcome(self):
        member, _ = confirmed()
        start, end = T0 + timedelta(hours=1), T0 + timedelta(hours=2)
        tick = timedelta(microseconds=1)
        dlist = DelegatedList(list_id="list.synthetic", version=2, delegates=(
            Delegate(handle="person.b", project_ids=(PROJECT,), valid_from=start, valid_until=end),
        ))
        for outcome, base in (("confirmed", candidate()), ("rejected", candidate()), ("superseded", member)):
            for at, allowed in ((start - tick, False), (start, True), (end - tick, True), (end, False)):
                with self.subTest(outcome=outcome, at=at):
                    made = decision(dlist, outcome, delegate="person.b", n=300, at=at)
                    if allowed:
                        result = decide(base, work_item=ITEM, decision=made, delegated_list=dlist)
                        self.assertEqual(result.revision, base.revision + 1)
                        self.assertEqual(result.bindings[0].state, outcome)
                        self.assertEqual(result.bindings[0].decision, made)
                    else:
                        self.assert_refused_unchanged(base, made, dlist, "not_delegated")

    def test_wrong_scope_and_same_version_changed_digest_fail_closed(self):
        member, _ = confirmed()
        current = delegated("person.b", version=2)
        wrong_scope = delegated("person.b", version=2, project_ids=(OTHER_PROJECT,))
        self.assertEqual(current.version, wrong_scope.version)
        self.assertNotEqual(current.digest(), wrong_scope.digest())
        for outcome, base in (("confirmed", candidate()), ("rejected", candidate()), ("superseded", member)):
            with self.subTest(outcome=outcome):
                made = decision(current, outcome, delegate="person.b", n=300)
                self.assert_refused_unchanged(base, made, wrong_scope, "list_mismatch")
                self.assert_refused_unchanged(
                    base, decision(wrong_scope, outcome, delegate="person.b", n=300), wrong_scope, "not_delegated"
                )
                self.assert_refused_unchanged(
                    base, decision(current, outcome, delegate="agent.a", n=300), current, "not_delegated"
                )

    def test_removal_transitions_keep_the_exact_decision_history(self):
        member, old_list = confirmed()
        original = member.binding(ITEM).decision
        current = delegated("person.b", version=2)
        revoked = apply_delegated_list(member, current, T0)
        self.assertEqual(revoked.revision, member.revision + 1)
        self.assertEqual(revoked.primary().level(), "confirmed_revoked")
        self.assertEqual(revoked.primary().decision, original)
        self.assert_refused_unchanged(
            revoked, decision(current, "rejected", delegate="person.a", n=300), current, "not_delegated"
        )
        self.assert_refused_unchanged(member, decision(old_list, "rejected", n=300), old_list, "use_supersede")
        self.assert_refused_unchanged(candidate(), decision(old_list, "superseded", n=300), old_list, "not_a_member")

        for base, outcome, history in ((candidate(), "rejected", ()), (member, "superseded", (original,)),
                                       (revoked, "rejected", (original,)), (revoked, "superseded", (original,))):
            with self.subTest(state=base.bindings[0].state, outcome=outcome):
                made = decision(current, outcome, delegate="person.b", n=300)
                result = decide(base, work_item=ITEM, decision=made, delegated_list=current)
                self.assertEqual(result.revision, base.revision + 1)
                self.assertEqual(result.members(), ())
                self.assertIsNone(result.binding(ITEM))
                self.assertIsNone(result.primary())
                archived, = result.bindings
                self.assertEqual((archived.state, archived.level()), (outcome, None))
                self.assertEqual(archived.prior_decisions, history)
                self.assertEqual(archived.decision, made)

    def test_revocation_does_not_free_a_work_item_for_another_project(self):
        member, _ = confirmed()
        dlist = delegated("person.b", version=2, project_ids=(PROJECT, OTHER_PROJECT))
        revoked = apply_delegated_list(member, dlist, T0)
        target = candidate(link(key="key-0002", link_id=UUID(int=11), project_id=OTHER_PROJECT))
        bind_target = decision(dlist, delegate="person.b", n=400)
        self.assert_refused_unchanged(target, bind_target, dlist, "bound_elsewhere", other_links=(revoked,))
        released = decide(revoked, work_item=ITEM, decision=decision(dlist, "superseded", delegate="person.b", n=300),
                          delegated_list=dlist)
        self.assertEqual(released.members(), ())
        self.assertEqual(target.members(), ())
        rebound = decide(target, work_item=ITEM, decision=bind_target, delegated_list=dlist, other_links=(released,))
        self.assertEqual(rebound.primary().decision, bind_target)
        self.assertIs(decide(rebound, work_item=ITEM, decision=bind_target, delegated_list=dlist), rebound)
