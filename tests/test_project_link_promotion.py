"""Synthetic contract tests for an opportunity's primary delivery target."""
from datetime import datetime, timezone
from unittest import TestCase
from uuid import UUID

from app.application.project_link.contracts import BindingDecision, MemberBinding, ProjectLink
from app.application.project_link.promotion import ContainerEvidence, PrimaryLink, PrimaryTarget, promote_primary
from app.domain.shared.identity import ExternalReference


KEY = ExternalReference(namespace='synthetic', key='demo-001')
OTHER_KEY = ExternalReference(namespace='synthetic', key='demo-002')
DIGEST = 'a' * 64


def opening(confirmed=False, *, link_no=1, key=KEY):
    fields = {}
    if confirmed:
        fields = dict(project_version=1, project_digest=DIGEST,
                      decision=BindingDecision(decision_id=UUID(int=5), outcome='confirmed', delegate='person',
                                               list_version=1, list_digest=DIGEST, evidence_ids=(UUID(int=6),),
                                               decided_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
    task = MemberBinding(work_item=f'task-{link_no}', role='primary', suggested_by='operator',
                         state='confirmed' if confirmed else 'candidate', **fields)
    return PrimaryLink(task_snapshot=ProjectLink(link_id=UUID(int=link_no), project_id=UUID(int=10 + link_no),
                                                 project_version=1, project_digest=DIGEST, key=key, bindings=(task,)))


def observation(kind='list', *, key=KEY, dedicated=True, evidence_no=30):
    return ContainerEvidence(target=PrimaryTarget(kind=kind, handle=f'{kind}-delivery'), project_key=key,
                             dedicated=dedicated, evidence_id=UUID(int=evidence_no))


class PrimaryPromotionTests(TestCase):
    def test_planning_only_stays_candidate(self):
        before = opening()
        self.assertIsNone(before.primary())
        self.assertEqual(promote_primary(before, (), expected_revision=1), ('delegate_review', before))
        self.assertEqual(before.task_snapshot.candidates()[0].state, 'candidate')

    def test_list_or_folder_takes_over_with_history_preserved(self):
        for kind in ('list', 'folder'):
            for confirmed in (False, True):
                with self.subTest(kind=kind, confirmed=confirmed):
                    before = opening(confirmed)
                    observed = observation(kind)
                    outcome, after = promote_primary(before, (observed,), expected_revision=1)
                    self.assertEqual(outcome, 'promoted')
                    self.assertEqual(after.primary(), observed.target)
                    self.assertEqual(after.active_handles(), (observed.target.handle,))
                    self.assertEqual(after.revision, 2)
                    self.assertEqual(after.task_snapshot, before.task_snapshot)
                    self.assertEqual(after.promotion.predecessor, before.primary())
                    self.assertEqual(after.promotion.evidence_ids, (observed.evidence_id,))
                    self.assertEqual(PrimaryLink.model_validate_json(after.model_dump_json()), after)

    def test_weak_or_ambiguous_evidence_leaves_primary_unchanged(self):
        before = opening(True)
        for observations in ((observation(dedicated=False),), (observation(key=None),),
                             (observation(key=OTHER_KEY),), (observation('task'),),
                             (observation(), observation('folder'))):
            with self.subTest(observations=observations):
                self.assertEqual(promote_primary(before, observations, expected_revision=1),
                                 ('delegate_review', before))

    def test_shared_parent_does_not_compete_and_replay_is_noop(self):
        before = opening(True)
        child = observation()
        outcome, after = promote_primary(before, (observation('folder', dedicated=False), child, child),
                                         expected_revision=1)
        self.assertEqual(outcome, 'promoted')
        self.assertEqual(after.promotion.evidence_ids, (child.evidence_id,))
        self.assertEqual(promote_primary(after, (child,), expected_revision=1), ('unchanged', after))

    def test_stale_revision_and_cross_link_conflict_are_atomic(self):
        before = opening(True)
        other = opening(True, link_no=2, key=OTHER_KEY)
        _, occupied = promote_primary(other, (observation(key=OTHER_KEY),), expected_revision=1)
        self.assertEqual(promote_primary(before, (observation(),), expected_revision=0), ('conflict', before))
        self.assertEqual(promote_primary(before, (observation(),), expected_revision=1, other_links=(occupied,)),
                         ('conflict', before))
        self.assertEqual(before.active_handles(), ('task-1',))
