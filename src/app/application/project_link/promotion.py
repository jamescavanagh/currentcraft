"""Typed, policy-driven primary handoff. No discovery, persistence, source writes or approvals."""
from __future__ import annotations

from typing import Iterable, Literal, Optional
from uuid import UUID

from pydantic import Field, PositiveInt, StrictBool, model_validator

from app.application.common.contracts import _Frozen
from app.domain.shared.identity import ExternalReference

from .contracts import Digest, Handle, MemberBinding, ProjectLink

TargetKind = Literal['task', 'list', 'folder']
POLICY_VERSION = 1


class PrimaryTarget(_Frozen):
    kind: TargetKind = Field(description='Type of primary target.')
    handle: Handle = Field(description='Opaque, globally unique target handle, not a business number.')


class ContainerEvidence(_Frozen):
    target: PrimaryTarget = Field(description='Observed target.')
    project_key: Optional[ExternalReference] = Field(default=None, description='Exact observed key, input only.')
    dedicated: StrictBool = Field(description='Whether evidence establishes a dedicated project container.')
    evidence_id: UUID = Field(description='Opaque reference to the observation.')


class PrimaryPromotion(_Frozen):
    predecessor: Optional[PrimaryTarget] = Field(description='Prior active task, or null if no primary was active.')
    successor: PrimaryTarget = Field(description='Dedicated delivery container becoming primary.')
    evidence_ids: tuple[UUID, ...] = Field(min_length=1, description='Opaque references to qualifying evidence.')
    policy_version: PositiveInt = Field(description='Version of the rule that promoted the container, not a delegate.')
    project_version: PositiveInt = Field(description='Project record version this promotion was based on.')
    project_digest: Digest = Field(description='Digest of the project record this promotion was based on.')

    @model_validator(mode='after')
    def _targets(self):
        if self.successor.kind not in ('list', 'folder'):
            raise ValueError('promotion requires a container successor')
        if self.predecessor is not None and (self.predecessor.kind != 'task' or
                                             self.predecessor.handle == self.successor.handle):
            raise ValueError('predecessor must be a distinct task')
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError('evidence IDs must be unique')
        return self


class PrimaryLink(_Frozen):
    """Effective binding aggregate plus its original task snapshot.

    Use primary() and active_handles() for current membership. The retained task snapshot is not a second live
    registry after promotion; the handoff supersedes its primary without rewriting a historical human decision.
    """

    task_snapshot: ProjectLink = Field(description='Task bindings and decisions retained across the handoff.')
    promotion: Optional[PrimaryPromotion] = Field(default=None, description='Recorded policy-driven handoff, if any.')

    @model_validator(mode='after')
    def _consistent(self):
        if self.promotion is not None:
            link = self.task_snapshot
            if self.promotion.predecessor != self._task_primary():
                raise ValueError('promotion must name the prior active primary')
            if (self.promotion.project_version, self.promotion.project_digest) != (link.project_version,
                                                                                   link.project_digest):
                raise ValueError('promotion must pin the project snapshot')
            if any(b.work_item == self.promotion.successor.handle for b in link.bindings):
                raise ValueError('opaque target handles must not alias task handles')
        return self

    def _task_primary(self) -> Optional[PrimaryTarget]:
        task = self.task_snapshot.primary()
        return PrimaryTarget(kind='task', handle=task.work_item) if task is not None else None

    @property
    def revision(self) -> int:
        return self.task_snapshot.revision + int(self.promotion is not None)

    def primary(self) -> Optional[PrimaryTarget]:
        return self.promotion.successor if self.promotion is not None else self._task_primary()

    def active_task_members(self) -> tuple[MemberBinding, ...]:
        return tuple(b for b in self.task_snapshot.members() if self.promotion is None or b.role != 'primary')

    def active_handles(self) -> tuple[str, ...]:
        tasks = tuple(b.work_item for b in self.active_task_members())
        return tasks if self.promotion is None else (*tasks, self.promotion.successor.handle)


PromotionOutcome = Literal['promoted', 'unchanged', 'delegate_review', 'conflict']


def promote_primary(link: PrimaryLink, evidence: Iterable[ContainerEvidence], *, expected_revision: int,
                    other_links: Iterable[PrimaryLink] = ()) -> tuple[PromotionOutcome, PrimaryLink]:
    """Evaluate a complete observation batch; return a replacement aggregate or the original, never a partial edit.

    The adapter supplies trusted evidence and a complete registry view. Persistence must compare-and-swap the whole
    aggregate and recheck cross-link uniqueness inside the same write; this pure check is not a concurrency lock.
    """
    snapshot = link.task_snapshot
    qualifying: dict[PrimaryTarget, set[UUID]] = {}
    for observed in evidence:
        if (observed.target.kind in ('list', 'folder') and observed.dedicated and
                observed.project_key == snapshot.key):
            qualifying.setdefault(observed.target, set()).add(observed.evidence_id)
    if not qualifying and link.promotion is None:
        return 'delegate_review', link
    if len(qualifying) != 1:
        return 'delegate_review', link
    target, ids = next(iter(qualifying.items()))
    if link.promotion is not None:
        return ('unchanged' if link.promotion.successor == target else 'delegate_review'), link
    if expected_revision != link.revision or any(b.work_item == target.handle for b in snapshot.bindings):
        return 'conflict', link
    if any(other.task_snapshot.link_id != snapshot.link_id and
           (snapshot.key == other.task_snapshot.key or target.handle in other.active_handles())
           for other in other_links):
        return 'conflict', link
    transition = PrimaryPromotion(predecessor=link.primary(), successor=target, evidence_ids=tuple(sorted(ids)),
                                  policy_version=POLICY_VERSION, project_version=snapshot.project_version,
                                  project_digest=snapshot.project_digest)
    return 'promoted', PrimaryLink(task_snapshot=snapshot, promotion=transition)
