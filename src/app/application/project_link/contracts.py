"""Project link contracts: one project, the external key its sources share, and the work items bound to it.

Design source: docs/architecture/PROJECT_LINK.md. Pydantic only; no files, drivers or connections. Handles are opaque:
apart from the external key and the status words inside a completion map, no contract here carries a source
identifier, a name or free text. Nothing in this module approves, releases or writes back.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Optional
from uuid import UUID

from pydantic import Field, NonNegativeInt, PositiveInt, StringConstraints, field_validator, model_validator

from app.application.common.contracts import _Frozen
from app.application.common.safeguards import canonical_digest
from app.domain.shared.identity import ExternalReference

SCHEMA_VERSION = "currentcraft-project-link/v1"
Handle = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.:-]{0,79}$")]
ReasonCode = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
StatusWord = Annotated[str, StringConstraints(min_length=1, max_length=120)]
MAX_DELEGATES = 256
MAX_BINDINGS = 1024
MAX_ENTRIES = 4096
MAX_PAIRS = 64

Role = Literal["primary", "implementation"]
BindingState = Literal["candidate", "confirmed", "confirmed_revoked", "rejected", "superseded"]
ConfidenceLevel = Literal["candidate", "confirmed_revoked", "confirmed"]
SuggestedBy = Literal["key_match", "name_match", "operator"]
KeyState = Literal["well_formed", "malformed"]
Outcome = Literal["confirmed", "rejected", "superseded"]
CompletionFlag = Literal["held", "blocked", "at_risk", "cancelled", "other"]
PairKind = Literal["completion", "date"]
FindingKind = Literal["agree", "differ", "one_side_unknown", "not_comparable", "stale"]

CONFIDENCE_LEVEL_MEANINGS = {
    "candidate": "Proposed and not yet decided. Not a member.",
    "confirmed_revoked": "Confirmed by a delegate who has since been revoked or has left the delegated list.",
    "confirmed": "Confirmed by a delegate who is on the current delegated list, in scope and in window.",
}
"""Meaning of every confidence level, lowest first. A level is a rule-derived label, never a score."""

FINDING_KIND_MEANINGS = {
    "agree": "Both sides known and equal under the declared mapping and tolerance.",
    "differ": "Both sides known and unequal. The owner's value is the reference.",
    "one_side_unknown": "A side has no value. The reason is kept.",
    "not_comparable": "No declared pair, or a value of the wrong kind for the pair.",
    "stale": "A side is older than the declared bound, so no agreement or difference is asserted.",
}
"""Meaning of every drift finding. A finding is an observation, never a repair and never an approval."""


def _aware(value: Optional[datetime], name: str) -> None:
    if value is not None and value.tzinfo is None:
        raise ValueError(f"{name} must be timezone-aware")


def _exact(value):
    if isinstance(value, (bool, float)):
        raise ValueError("a completion fraction is an exact decimal, never a float or a bool")
    return value


class Delegate(_Frozen):
    """One person who may confirm or reject bindings, in a scope and a validity window. Nothing else is granted."""

    handle: Handle = Field(description="Opaque resource handle of the delegate. Never a name or an address.")
    resource_kind: Literal["person"] = Field(default="person", description="A delegate is a person. An automated "
                                             "resource may propose a candidate and can never be listed here.")
    all_projects: bool = Field(default=False, description="True when the delegate may decide for every project.")
    project_ids: tuple[UUID, ...] = Field(default=(), description="Opaque project ids the delegate may decide for; "
                                          "empty exactly when all_projects is true.")
    valid_from: datetime = Field(description="Start of the validity window, inclusive (timezone-aware).")
    valid_until: Optional[datetime] = Field(default=None, description="End of the validity window, exclusive; null "
                                            "for an open window.")

    @model_validator(mode="after")
    def _rules(self):
        _aware(self.valid_from, "valid_from")
        _aware(self.valid_until, "valid_until")
        if self.valid_until is not None and self.valid_until <= self.valid_from:
            raise ValueError("valid_until must be after valid_from")
        if self.all_projects == bool(self.project_ids):
            raise ValueError("a delegate has either all_projects or a non-empty project_ids, never both")
        if len(set(self.project_ids)) != len(self.project_ids):
            raise ValueError("project_ids must be unique")
        return self

    def allows(self, project_id: UUID, at: datetime) -> bool:
        in_window = self.valid_from <= at and (self.valid_until is None or at < self.valid_until)
        return in_window and (self.all_projects or project_id in self.project_ids)


class DelegatedList(_Frozen):
    """The versioned list of who may confirm or reject a binding. Declarative data, pinned by its digest."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    list_id: Handle = Field(description="Opaque handle of the list.")
    version: PositiveInt = Field(description="Version of the list. A decision records the version it was checked "
                                 "against.")
    delegates: tuple[Delegate, ...] = Field(default=(), max_length=MAX_DELEGATES,
                                            description="Delegates; handles are unique.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        handles = [d.handle for d in self.delegates]
        if len(set(handles)) != len(handles):
            raise ValueError("delegate handles must be unique")
        return self

    def digest(self) -> str:
        """SHA-256 of the canonical list. A loader compares it with the pinned value before use."""
        return canonical_digest(self.model_dump(mode="json"))

    def allows(self, handle: str, project_id: UUID, at: datetime) -> bool:
        return any(d.handle == handle and d.allows(project_id, at) for d in self.delegates)


class BindingDecision(_Frozen):
    """One human decision about one binding. It confirms membership; it never approves work or moves a release."""

    decision_id: UUID = Field(description="Opaque id minted once per decision and reused unchanged on a retry.")
    outcome: Outcome = Field(description="confirmed, rejected, or superseded (explicit removal or rebinding).")
    delegate: Handle = Field(description="Handle of the delegate who decided.")
    list_version: PositiveInt = Field(description="Delegated list version the decision was checked against.")
    list_digest: Digest = Field(description="Digest of that delegated list.")
    evidence_ids: tuple[UUID, ...] = Field(min_length=1, description="Evidence the decision rests on; at least one, "
                                           "unique.")
    decided_at: datetime = Field(description="When the delegate decided (timezone-aware).")

    @model_validator(mode="after")
    def _rules(self):
        _aware(self.decided_at, "decided_at")
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("evidence_ids must be unique")
        return self


class MemberBinding(_Frozen):
    """The statement that a work item belongs to a project link, with its role, state and decision history."""

    work_item: Handle = Field(description="Opaque handle of the observed work item. A source occurrence, not "
                              "approved work.")
    role: Role = Field(description="primary or implementation. Part of the binding and confirmed with it.")
    state: BindingState = Field(description="candidate, confirmed, confirmed_revoked, rejected or superseded.")
    suggested_by: SuggestedBy = Field(description="What proposed the binding. A key match never binds by itself.")
    key_state: KeyState = Field(default="well_formed", description="Whether the observed key satisfied the "
                                "configured shape. A malformed key is held and never corrected.")
    reason: Optional[ReasonCode] = Field(default=None, description="Reason code; required for a malformed key.")
    decision: Optional[BindingDecision] = Field(default=None, description="The decision in force; null only for a "
                                                "candidate.")
    prior_decisions: tuple[BindingDecision, ...] = Field(default=(), description="Earlier decisions on this "
                                                         "binding, oldest first. Nothing is deleted.")
    project_version: Optional[PositiveInt] = Field(default=None, description="Project record version the binding "
                                                   "was confirmed against.")
    project_digest: Optional[Digest] = Field(default=None, description="Digest of that project record version.")

    @model_validator(mode="after")
    def _rules(self):
        if self.key_state == "malformed" and self.reason is None:
            raise ValueError("a malformed key needs a reason")
        pinned = self.project_version is not None and self.project_digest is not None
        if self.state == "candidate":
            if self.decision is not None:
                raise ValueError("a candidate has no decision in force")
        elif self.decision is None:
            raise ValueError("a decided binding carries its decision")
        elif self.state in ("confirmed", "confirmed_revoked"):
            if self.decision.outcome != "confirmed" or not pinned or self.key_state != "well_formed":
                raise ValueError("a member needs a confirming decision, a pinned project version and a well-formed key")
        elif self.decision.outcome != self.state:
            raise ValueError("the decision outcome must match the binding state")
        return self

    def is_member(self) -> bool:
        return self.state in ("confirmed", "confirmed_revoked")

    def is_active(self) -> bool:
        return self.state == "candidate" or self.is_member()

    def level(self) -> Optional[str]:
        """Confidence level, or None for a rejected or superseded binding."""
        return self.state if self.is_active() else None


class ProjectLink(_Frozen):
    """The aggregate: one project, one external key, and the bindings of work items to it."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    link_id: UUID = Field(description="Opaque identity of the link; never a business number.")
    project_id: UUID = Field(description="Opaque project identity.")
    project_version: PositiveInt = Field(description="Project record version the link currently refers to.")
    project_digest: Digest = Field(description="Digest of that project record version.")
    key: ExternalReference = Field(description="The external key the sources share. A source label, never an "
                                   "identity.")
    revision: PositiveInt = Field(default=1, description="Revision of the link; every change produces the next one.")
    bindings: tuple[MemberBinding, ...] = Field(default=(), max_length=MAX_BINDINGS,
                                                description="Candidates, members and history, in order of arrival.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        active = [b.work_item for b in self.bindings if b.is_active()]
        if len(set(active)) != len(active):
            raise ValueError("a work item has at most one active binding in a link")
        if sum(1 for b in self.bindings if b.is_member() and b.role == "primary") > 1:
            raise ValueError("a link has at most one primary member")
        return self

    def binding(self, work_item: str) -> Optional[MemberBinding]:
        """The active binding of a work item, if any."""
        return next((b for b in self.bindings if b.is_active() and b.work_item == work_item), None)

    def members(self) -> tuple[MemberBinding, ...]:
        return tuple(b for b in self.bindings if b.is_member())

    def candidates(self) -> tuple[MemberBinding, ...]:
        return tuple(b for b in self.bindings if b.state == "candidate")

    def primary(self) -> Optional[MemberBinding]:
        return next((b for b in self.members() if b.role == "primary"), None)


class CompletionEntry(_Frozen):
    """One status word of one source scope, mapped to a declared completion fraction or to none with a reason."""

    source: Handle = Field(description="Source the status belongs to.")
    scope: Handle = Field(description="Status scope inside the source; statuses differ by scope.")
    status: StatusWord = Field(description="The status word. It lives only inside the map and is never kept in an "
                               "observation.")
    order: Optional[NonNegativeInt] = Field(default=None, description="Position along the scope's order of "
                                            "progress; set exactly when a fraction is set.")
    fraction: Optional[Decimal] = Field(default=None, description="Declared completion fraction from 0 to 1. A "
                                        "dictionary weight, not a measurement; 1 is not approval.")
    flag: Optional[CompletionFlag] = Field(default=None, description="Why a status has no fraction: held, blocked, "
                                           "at_risk, cancelled or other.")
    reason: Optional[ReasonCode] = Field(default=None, description="Reason code; required when there is no "
                                         "fraction.")

    @field_validator("fraction", mode="before")
    @classmethod
    def _exact_fraction(cls, value):
        return _exact(value)

    @model_validator(mode="after")
    def _rules(self):
        if self.fraction is not None:
            if not Decimal(0) <= self.fraction <= Decimal(1):
                raise ValueError("a completion fraction lies between 0 and 1")
            if self.order is None or self.flag is not None or self.reason is not None:
                raise ValueError("a progress status has an order and neither a flag nor a reason")
        elif self.reason is None or self.order is not None:
            raise ValueError("a status without a fraction has a reason and no order")
        return self


class CompletionMapReview(_Frozen):
    """The review that makes one completion map version usable. It accepts a convention, not a measurement."""

    reviewer: Handle = Field(description="Handle of the reviewer.")
    reviewed_at: datetime = Field(description="When the version was reviewed (timezone-aware).")
    reviewed_digest: Digest = Field(description="Content digest that was reviewed. Any later edit no longer matches.")

    @model_validator(mode="after")
    def _rules(self):
        _aware(self.reviewed_at, "reviewed_at")
        return self


class CompletionMap(_Frozen):
    """Declared data that turns status words into completion fractions. Unused until its version is reviewed."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    map_id: Handle = Field(description="Opaque handle of the map.")
    version: PositiveInt = Field(description="Version of the map.")
    entries: tuple[CompletionEntry, ...] = Field(default=(), max_length=MAX_ENTRIES,
                                                 description="Entries; (source, scope, status) is unique.")
    review: Optional[CompletionMapReview] = Field(default=None, description="Review record; null for a proposal.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        keys = [(e.source, e.scope, e.status) for e in self.entries]
        if len(set(keys)) != len(keys):
            raise ValueError("(source, scope, status) must be unique")
        scopes: dict = {}
        for entry in self.entries:
            if entry.fraction is not None:
                scopes.setdefault((entry.source, entry.scope), []).append((entry.order, entry.fraction))
        for steps in scopes.values():
            steps.sort()
            orders = [order for order, _ in steps]
            fractions = [fraction for _, fraction in steps]
            if len(set(orders)) != len(orders) or fractions != sorted(fractions):
                raise ValueError("within a scope, orders are unique and fractions never decrease along them")
        return self

    def content_digest(self) -> str:
        """SHA-256 of everything except the review, so a review can name what it reviewed."""
        return canonical_digest(self.model_dump(mode="json", exclude={"review"}))

    def is_reviewed(self) -> bool:
        return self.review is not None and self.review.reviewed_digest == self.content_digest()


class CompletionReading(_Frozen):
    """What is kept from a status: a fraction, or no fraction with a reason. Never the status word."""

    fraction: Optional[Decimal] = Field(default=None, description="Declared completion fraction from 0 to 1; null "
                                        "when the status has none. Null is not zero.")
    flag: Optional[CompletionFlag] = Field(default=None, description="Flag of a status without a fraction.")
    reason: Optional[ReasonCode] = Field(default=None, description="Reason there is no fraction, for example "
                                         "unmapped.")
    map_id: Handle = Field(description="Completion map the reading came from.")
    map_version: PositiveInt = Field(description="Version of that map.")
    map_digest: Digest = Field(description="Content digest of that map version.")

    @field_validator("fraction", mode="before")
    @classmethod
    def _exact_fraction(cls, value):
        return _exact(value)

    @model_validator(mode="after")
    def _rules(self):
        if self.fraction is not None:
            if not Decimal(0) <= self.fraction <= Decimal(1) or self.flag is not None or self.reason is not None:
                raise ValueError("a reading with a fraction lies between 0 and 1 and has no flag or reason")
        elif self.reason is None:
            raise ValueError("a reading without a fraction has a reason")
        return self


class Freshness(_Frozen):
    """For one source: the time of the observation used and the checkpoint it came from."""

    source: Handle = Field(description="Source the observation came from.")
    observed_at: datetime = Field(description="When the source was read (timezone-aware).")
    checkpoint: Handle = Field(description="Opaque handle of the checkpoint the read belongs to.")

    @model_validator(mode="after")
    def _rules(self):
        _aware(self.observed_at, "observed_at")
        return self


class ObservedValue(_Frozen):
    """One minimized field of an observation: a completion reading, a calendar date, or nothing with a reason."""

    field: Handle = Field(description="Opaque handle of the field.")
    completion: Optional[CompletionReading] = Field(default=None, description="Completion reading, for a status.")
    on: Optional[date] = Field(default=None, description="Calendar date, for a date field. Never an instant.")
    missing_reason: Optional[ReasonCode] = Field(default=None, description="Why the field has no value.")

    @model_validator(mode="after")
    def _rules(self):
        if sum(v is not None for v in (self.completion, self.on, self.missing_reason)) != 1:
            raise ValueError("an observed value is exactly one of a completion, a date or a missing reason")
        return self


class SourceObservation(_Frozen):
    """One versioned, minimized reading of one source record at one source time."""

    source: Handle = Field(description="Source the record was read from.")
    record: Handle = Field(description="Opaque handle of the record. Never the source identifier.")
    source_updated_at: datetime = Field(description="When the source says the record last changed (timezone-aware).")
    observed_at: datetime = Field(description="When the record was read (timezone-aware).")
    checkpoint: Handle = Field(description="Opaque handle of the checkpoint the read belongs to.")
    values: tuple[ObservedValue, ...] = Field(default=(), description="Minimized fields; field handles are unique.")

    @model_validator(mode="after")
    def _rules(self):
        _aware(self.source_updated_at, "source_updated_at")
        _aware(self.observed_at, "observed_at")
        fields = [v.field for v in self.values]
        if len(set(fields)) != len(fields):
            raise ValueError("field handles must be unique")
        return self

    def value(self, field: str) -> Optional[ObservedValue]:
        return next((v for v in self.values if v.field == field), None)

    def content_digest(self) -> str:
        """Digest of the record's content, independent of when it was read and of the order of its fields."""
        values = sorted((v.model_dump(mode="json") for v in self.values), key=lambda v: v["field"])
        return canonical_digest({"source": self.source, "record": self.record, "values": values})

    def freshness(self) -> Freshness:
        return Freshness(source=self.source, observed_at=self.observed_at, checkpoint=self.checkpoint)


class ComparisonPair(_Frozen):
    """One declared pair of fields that may be compared, and the single source that owns the value."""

    name: Handle = Field(description="Handle of the pair.")
    kind: PairKind = Field(description="completion or date. Statuses are compared only as completion fractions.")
    owner: Handle = Field(description="Source whose value is the reference. Not authority to change the other side.")
    left_source: Handle = Field(description="First source.")
    left_field: Handle = Field(description="Field on the first source.")
    right_source: Handle = Field(description="Second source; differs from the first.")
    right_field: Handle = Field(description="Field on the second source.")

    @model_validator(mode="after")
    def _rules(self):
        if self.left_source == self.right_source or self.owner not in (self.left_source, self.right_source):
            raise ValueError("a pair compares two different sources and is owned by one of them")
        return self


class ComparisonMap(_Frozen):
    """The declared pairs. A pair that is not declared here is never compared."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    map_id: Handle = Field(description="Opaque handle of the map.")
    version: PositiveInt = Field(description="Version of the map.")
    pairs: tuple[ComparisonPair, ...] = Field(default=(), max_length=MAX_PAIRS, description="Pairs; names are unique.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        names = [p.name for p in self.pairs]
        if len(set(names)) != len(names):
            raise ValueError("pair names must be unique")
        return self

    def pair(self, name: str) -> Optional[ComparisonPair]:
        return next((p for p in self.pairs if p.name == name), None)

    def digest(self) -> str:
        return canonical_digest(self.model_dump(mode="json"))


class DriftFinding(_Frozen):
    """The result of comparing one pair. A finding reports; it never repairs."""

    pair: Handle = Field(description="Handle of the pair that was asked for.")
    kind: FindingKind = Field(description="agree, differ, one_side_unknown, not_comparable or stale.")
    owner: Optional[Handle] = Field(default=None, description="Owning source of a declared pair; null when the pair "
                                    "is not declared.")
    reason: Optional[ReasonCode] = Field(default=None, description="Reason code for anything other than agree or "
                                         "differ.")


class DriftReport(_Frozen):
    """One read-only comparison of one member across two sources, with its envelope."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    run_id: UUID = Field(description="Opaque id of the run that produced the report.")
    link_id: UUID = Field(description="Project link the member belongs to.")
    work_item: Handle = Field(description="Opaque handle of the member.")
    level: ConfidenceLevel = Field(description="Confidence level of the binding when the report was produced.")
    produced_at: datetime = Field(description="When the report was produced (timezone-aware).")
    findings: tuple[DriftFinding, ...] = Field(default=(), description="One finding per pair that was asked for.")
    freshness: tuple[Freshness, ...] = Field(default=(), description="Freshness of each source used.")
    comparison_digest: Digest = Field(description="Digest of the comparison map used.")
    completion_digests: tuple[Digest, ...] = Field(default=(), description="Content digests of the completion maps "
                                                   "behind the readings, sorted.")
    meaning: Literal["observation_not_approval"] = Field(default="observation_not_approval", description="What the "
                                                         "report is: an observation, never an approval.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        _aware(self.produced_at, "produced_at")
        return self


CONTRACTS = (Delegate, DelegatedList, BindingDecision, MemberBinding, ProjectLink, CompletionEntry,
             CompletionMapReview, CompletionMap, CompletionReading, Freshness, ObservedValue, SourceObservation,
             ComparisonPair, ComparisonMap, DriftFinding, DriftReport)
