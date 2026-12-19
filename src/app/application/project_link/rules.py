"""Project link rules: pure functions over the contracts. No I/O, no clock, no randomness.

Design source: docs/architecture/PROJECT_LINK.md. Every function returns a new value and leaves its inputs untouched.
A refusal is a ``Refused`` with a reason code, and nothing is changed. Nothing here approves work, repairs a source
or writes back.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable, Literal, Optional, Sequence
from uuid import UUID

from .contracts import (BindingDecision, ComparisonMap, ComparisonPair, CompletionMap, CompletionReading,
                        DelegatedList, DriftFinding, DriftReport, MemberBinding, ObservedValue, ProjectLink,
                        SourceObservation)

TOLERANCE = Decimal("0.05")
"""Two completion fractions agree when they are no more than this far apart, inclusive: five percentage points."""
DATE_SLACK_DAYS = 1
"""Two calendar dates agree when they are no more than this many days apart, inclusive."""

REFUSALS = {
    "digest_mismatch": "Declared data does not match its pinned digest.",
    "already_bound": "The work item already has an active binding in this link.",
    "list_mismatch": "The decision names another delegated list version or digest than the one in force.",
    "not_delegated": "The delegate is not on the list, or is outside its scope or window at decision time.",
    "no_binding": "The work item has no active binding in this link.",
    "malformed_key": "A binding whose key is malformed is held and cannot be confirmed.",
    "already_confirmed": "The binding is already confirmed by another decision.",
    "second_primary": "The link already has a primary member.",
    "bound_elsewhere": "The work item is already a member of another link.",
    "use_supersede": "A confirmed member is removed by a superseding decision, not by a rejection.",
    "not_a_member": "The work item is not a member of this link.",
    "unreviewed_map": "The completion map version has no review that matches its content.",
    "different_record": "The observation belongs to another source record.",
    "older_observation": "The observation is older than the stored one.",
    "projection_drift": "The observation differs from the stored one at the same source time.",
}
"""Every refusal code and what it means."""


class Refused(Exception):
    """A rule refused the request. Nothing was changed. ``code`` is one of ``REFUSALS``."""

    def __init__(self, code: str):
        super().__init__(f"{code}: {REFUSALS[code]}")
        self.code = code


def require_digest(actual: str, expected: str) -> None:
    """Refuse declared data whose digest is not the pinned one. A loader calls this before use."""
    if actual != expected:
        raise Refused("digest_mismatch")


# --- bindings -----------------------------------------------------------------------------------------------------

def _replace(link: ProjectLink, old: Optional[MemberBinding], new: MemberBinding) -> ProjectLink:
    bindings = [new if b is old else b for b in link.bindings] if old is not None else [*link.bindings, new]
    body = link.model_dump()
    body.update(revision=link.revision + 1, bindings=[b.model_dump() for b in bindings])
    return ProjectLink.model_validate(body)


def propose(link: ProjectLink, *, work_item: str, role: str, suggested_by: str, key_state: str = "well_formed",
            reason: Optional[str] = None) -> ProjectLink:
    """Add a candidate. A key match proposes a binding and nothing more; proposing the same candidate again is a
    harmless retry."""
    candidate = MemberBinding(work_item=work_item, role=role, state="candidate", suggested_by=suggested_by,
                              key_state=key_state, reason=reason)
    held = link.binding(work_item)
    if held is not None:
        if held == candidate:
            return link
        raise Refused("already_bound")
    return _replace(link, None, candidate)


def decide(link: ProjectLink, *, work_item: str, decision: BindingDecision, delegated_list: DelegatedList,
           other_links: Iterable[ProjectLink] = ()) -> ProjectLink:
    """Apply one delegate decision to one binding.

    The decision is checked against the delegated list in force at decision time. Confirming makes the candidate a
    member, or restores a ``confirmed_revoked`` member, and pins the project version. Rejecting closes a candidate
    or a revoked member. Superseding removes a member explicitly. Earlier decisions are kept on the binding.
    """
    if decision.list_version != delegated_list.version or decision.list_digest != delegated_list.digest():
        raise Refused("list_mismatch")
    if not delegated_list.allows(decision.delegate, link.project_id, decision.decided_at):
        raise Refused("not_delegated")
    held = link.binding(work_item)
    if held is None:
        raise Refused("no_binding")
    if held.decision is not None and held.decision.decision_id == decision.decision_id:
        return link
    history = held.prior_decisions + ((held.decision,) if held.decision is not None else ())
    changes: dict = {}
    if decision.outcome == "confirmed":
        if held.key_state != "well_formed":
            raise Refused("malformed_key")
        if held.state == "confirmed":
            raise Refused("already_confirmed")
        primary = link.primary()
        if held.role == "primary" and primary is not None and primary.work_item != work_item:
            raise Refused("second_primary")
        if any(other.link_id != link.link_id and any(m.work_item == work_item for m in other.members())
               for other in other_links):
            raise Refused("bound_elsewhere")
        changes.update(state="confirmed", project_version=link.project_version, project_digest=link.project_digest)
    elif decision.outcome == "rejected":
        if held.state == "confirmed":
            raise Refused("use_supersede")
        changes.update(state="rejected")
    else:
        if not held.is_member():
            raise Refused("not_a_member")
        changes.update(state="superseded")
    body = held.model_dump()
    body.update(changes, decision=decision.model_dump(), prior_decisions=[d.model_dump() for d in history])
    return _replace(link, held, MemberBinding.model_validate(body))


def apply_delegated_list(link: ProjectLink, delegated_list: DelegatedList, at: datetime) -> ProjectLink:
    """Lower to ``confirmed_revoked`` every confirmed binding whose delegate the list no longer allows at ``at``.

    Nothing is unbound, deleted or restored: a revoked member returns to ``confirmed`` only through a new decision.
    """
    bindings, changed = [], False
    for held in link.bindings:
        if held.state == "confirmed" and not delegated_list.allows(held.decision.delegate, link.project_id, at):
            held = MemberBinding.model_validate({**held.model_dump(), "state": "confirmed_revoked"})
            changed = True
        bindings.append(held)
    if not changed:
        return link
    body = link.model_dump()
    body.update(revision=link.revision + 1, bindings=[b.model_dump() for b in bindings])
    return ProjectLink.model_validate(body)


def registry_violations(links: Sequence[ProjectLink]) -> tuple[str, ...]:
    """Cross-link rules: one link per external key, and a work item is a member of at most one link.

    Returns the codes of the rules that are broken. No code picks a winner.
    """
    keys = [(link.key.namespace, link.key.key) for link in links]
    members = [m.work_item for link in links for m in link.members()]
    broken = []
    if len(set(keys)) != len(keys):
        broken.append("duplicate_key")
    if len(set(members)) != len(members):
        broken.append("member_of_two_links")
    return tuple(broken)


# --- completion ---------------------------------------------------------------------------------------------------

def read_completion(completion_map: CompletionMap, *, source: str, scope: str, status: str) -> CompletionReading:
    """Turn a status word into a completion reading and drop the word. An unreviewed map is refused, and a status
    the map does not know yields no fraction with the reason ``unmapped``, never zero."""
    if not completion_map.is_reviewed():
        raise Refused("unreviewed_map")
    pinned = dict(map_id=completion_map.map_id, map_version=completion_map.version,
                  map_digest=completion_map.content_digest())
    entry = next((e for e in completion_map.entries if (e.source, e.scope, e.status) == (source, scope, status)),
                 None)
    if entry is None:
        return CompletionReading(reason="unmapped", **pinned)
    return CompletionReading(fraction=entry.fraction, flag=entry.flag, reason=entry.reason, **pinned)


def arc_turns(reading: CompletionReading) -> Optional[Decimal]:
    """The filled arc on the 2D circle, in turns: the angle is ``2 * pi`` times this value.

    The arc runs from 0 to the returned value and is never reduced modulo a full turn, so an empty arc (0) and a
    full circle (1) are different readings. No fraction means no arc.
    """
    return reading.fraction


def compare_completion(left: CompletionReading, right: CompletionReading, *,
                       tolerance: Decimal = TOLERANCE) -> Literal["agree", "differ", "one_side_unknown"]:
    if left.fraction is None or right.fraction is None:
        return "one_side_unknown"
    return "agree" if abs(left.fraction - right.fraction) <= tolerance else "differ"


def compare_dates(left: Optional[date], right: Optional[date], *,
                  slack_days: int = DATE_SLACK_DAYS) -> Literal["agree", "differ", "one_side_unknown"]:
    if left is None or right is None:
        return "one_side_unknown"
    return "agree" if abs((left - right).days) <= slack_days else "differ"


# --- observations -------------------------------------------------------------------------------------------------

def accept_observation(stored: Optional[SourceObservation],
                       incoming: SourceObservation) -> Literal["store", "replay"]:
    """Decide what to do with an observation. The same content is a replay and stores no new version; an older
    observation, or different content at the same source time, is refused."""
    if stored is None:
        return "store"
    if (stored.source, stored.record) != (incoming.source, incoming.record):
        raise Refused("different_record")
    if incoming.source_updated_at < stored.source_updated_at:
        raise Refused("older_observation")
    if incoming.content_digest() == stored.content_digest():
        return "replay"
    if incoming.source_updated_at == stored.source_updated_at:
        raise Refused("projection_drift")
    return "store"


def is_stale(observation: SourceObservation, at: datetime, bound: timedelta) -> bool:
    return at - observation.observed_at > bound


# --- reconciliation -----------------------------------------------------------------------------------------------

def _side(pair_source: str, field: str, observations: Sequence[SourceObservation]):
    observation = next((o for o in observations if o.source == pair_source), None)
    return observation, (observation.value(field) if observation is not None else None)


def _finding(pair: ComparisonPair, left: Optional[ObservedValue], right: Optional[ObservedValue], *,
             tolerance: Decimal, slack_days: int) -> DriftFinding:
    def unknown(reason: str) -> DriftFinding:
        return DriftFinding(pair=pair.name, kind="one_side_unknown", owner=pair.owner, reason=reason)

    for value in (left, right):
        if value is None:
            return unknown("field_not_observed")
        if value.missing_reason is not None:
            return unknown(value.missing_reason)
    if pair.kind == "completion":
        if left.completion is None or right.completion is None:
            return DriftFinding(pair=pair.name, kind="not_comparable", owner=pair.owner, reason="wrong_kind")
        kind = compare_completion(left.completion, right.completion, tolerance=tolerance)
        if kind == "one_side_unknown":
            return unknown(left.completion.reason or right.completion.reason)
    else:
        if left.on is None or right.on is None:
            return DriftFinding(pair=pair.name, kind="not_comparable", owner=pair.owner, reason="wrong_kind")
        kind = compare_dates(left.on, right.on, slack_days=slack_days)
    return DriftFinding(pair=pair.name, kind=kind, owner=pair.owner)


def reconcile(*, run_id: UUID, link: ProjectLink, work_item: str, comparison: ComparisonMap,
              observations: Sequence[SourceObservation], at: datetime, stale_after: timedelta,
              pairs: Optional[Sequence[str]] = None, tolerance: Decimal = TOLERANCE,
              slack_days: int = DATE_SLACK_DAYS) -> DriftReport:
    """Compare the declared pairs for one member and report. Nothing is repaired or written.

    Only declared pairs are compared: a name that ``comparison`` does not declare yields ``not_comparable`` without
    looking at any value. ``stale`` wins over every other finding when a side is older than ``stale_after``.
    """
    held = link.binding(work_item)
    if held is None or not held.is_member():
        raise Refused("not_a_member")
    findings = []
    for name in (pairs if pairs is not None else [p.name for p in comparison.pairs]):
        pair = comparison.pair(name)
        if pair is None:
            findings.append(DriftFinding(pair=name, kind="not_comparable", reason="undeclared_pair"))
            continue
        left_obs, left = _side(pair.left_source, pair.left_field, observations)
        right_obs, right = _side(pair.right_source, pair.right_field, observations)
        if left_obs is None or right_obs is None:
            findings.append(DriftFinding(pair=name, kind="one_side_unknown", owner=pair.owner,
                                         reason="source_not_observed"))
        elif is_stale(left_obs, at, stale_after) or is_stale(right_obs, at, stale_after):
            findings.append(DriftFinding(pair=name, kind="stale", owner=pair.owner, reason="past_freshness_bound"))
        else:
            findings.append(_finding(pair, left, right, tolerance=tolerance, slack_days=slack_days))
    digests = sorted({v.completion.map_digest for o in observations for v in o.values if v.completion is not None})
    return DriftReport(run_id=run_id, link_id=link.link_id, work_item=work_item, level=held.level(), produced_at=at,
                       findings=tuple(findings), freshness=tuple(o.freshness() for o in observations),
                       comparison_digest=comparison.digest(), completion_digests=tuple(digests))
