"""Workspace plan contracts: ERP snapshot, org chart, workspace inventory, policies, readings, plan and receipts.

Design source: docs/architecture/WORKSPACE_PLAN.md. Pydantic only; no files, drivers or connections. Handles are
opaque. Apart from the external key on a project and on an observed container, no contract here carries a source
identifier, a name, an address or free text. Nothing in this module approves, releases or writes.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Optional
from uuid import UUID

from pydantic import Field, PositiveInt, StringConstraints, field_validator, model_validator

from app.application.common.contracts import _Frozen
from app.application.common.safeguards import canonical_digest
from app.domain.shared.identity import ExternalReference

SCHEMA_VERSION = "currentcraft-workspace-plan/v1"
Handle = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.:-]{0,79}$")]
ReasonCode = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
MAX_ROWS = 100_000

LineCategory = Literal["internal_labor", "outsourced_labor", "vendor_service", "equipment", "material", "travel",
                       "other"]
AmountBasis = Literal["sell", "cost", "budget"]
Membership = Literal["full_member", "contractor", "external", "unknown"]
AccountRole = Literal["primary", "secondary"]
ProjectStatus = Literal["opportunity", "active", "on_hold", "closed", "unknown"]
Completeness = Literal["complete", "partial"]
ContainerKind = Literal["task", "list", "folder"]
SpaceKind = Literal["regional", "personal", "calendar", "other"]
AccessLevel = Literal["none", "view", "comment", "edit", "full"]
Tier = Literal["opportunity", "project", "major_project"]
MatchOutcome = Literal["matched", "unmatched", "ambiguous", "no_key"]
DiscoveryOutcome = Literal["found", "not_found", "conflict"]
CommandKind = Literal["create_personal_space", "create_container", "relocate_container", "promote_container",
                      "attach_sizing_doc", "set_access", "tag_container"]
StatusOutcome = Literal["absent", "applied", "unknown"]
ReceiptOutcome = Literal["applied", "already_applied", "rejected", "unknown"]

ACCESS_ORDER: tuple[str, ...] = ("none", "view", "comment", "edit", "full")
"""Access levels, lowest first. The highest applying level wins."""
CONTAINER_ORDER: tuple[str, ...] = ("task", "list", "folder")
"""Container kinds, smallest first."""
TIER_CONTAINER = {"opportunity": "task", "project": "list", "major_project": "folder"}
"""Target container kind for each tier (R7)."""
THIRD_PARTY = frozenset({"outsourced_labor", "vendor_service"})
"""Line categories counted as third-party involvement (R5)."""

MATCH_OUTCOME_MEANINGS = {
    "matched": "Exactly one org chart person carries the user's match key, and the account resolves to one primary.",
    "unmatched": "No org chart person carries the user's match key.",
    "ambiguous": "Two or more org chart people carry the key, or the key has two primary accounts (or several "
                 "secondaries and no primary). Held for a person; no access.",
    "no_key": "The user has no match key, so nothing is compared.",
}
DISCOVERY_OUTCOME_MEANINGS = {
    "found": "Exactly one home by exact external key: one dedicated list or folder, or else one task.",
    "not_found": "No container carries the project's external key.",
    "conflict": "Two or more qualifying homes. Held for a person; no winner is picked.",
}
RECEIPT_OUTCOME_MEANINGS = {
    "applied": "The destination verified the command's effect after this run applied it.",
    "already_applied": "The destination already had the effect; nothing was written.",
    "rejected": "The destination refused the command. Execution stopped.",
    "unknown": "The outcome could not be verified. Execution stopped; never retried blindly.",
}


def _aware(value: Optional[datetime], name: str) -> None:
    if value is not None and value.tzinfo is None:
        raise ValueError(f"{name} must be timezone-aware")


def _exact(value):
    if isinstance(value, (bool, float)):
        raise ValueError("amounts, hours and shares are exact decimals, never floats or bools")
    return value


def _unique(values, what: str) -> None:
    values = list(values)
    if len(set(values)) != len(values):
        raise ValueError(f"{what} must be unique")


# --- R1: ERP snapshot ---------------------------------------------------------------------------------------------

class StakeholderAssignment(_Frozen):
    """One user holding one stakeholder role on one project. A role is a configured handle, never a title."""

    user_ref: Handle = Field(description="Opaque handle of the ERP user in the same snapshot.")
    role: Handle = Field(description="Opaque stakeholder role handle, matched against AccessPolicy role rules.")


class ErpUser(_Frozen):
    """One ERP user, sanitized. A user is a resource, never an object."""

    user_ref: Handle = Field(description="Opaque handle of the user, unique in the snapshot.")
    match_key: Optional[Digest] = Field(default=None, description="Opaque match key from the private sanitizer; "
                                        "compared for equality only. Null when the source has nothing to match.")
    membership: Membership = Field(default="unknown", description="Membership class reported by the source.")
    account_role: AccountRole = Field(default="primary", description="primary for a person's main account (the "
                                      "single sign-on account), secondary for another account of the same person "
                                      "(a native login). Accounts of one person share a match key (R2).")


class ErpProject(_Frozen):
    """One ERP project, sanitized. The external key is matching evidence, never internal identity."""

    project_id: UUID = Field(description="Opaque project id, stable across snapshots.")
    external_key: ExternalReference = Field(description="Source namespace and key; compared for exact equality "
                                            "with keys observed on containers. Never shown on a public surface.")
    region: Optional[Handle] = Field(default=None, description="Opaque region handle; null when the source has "
                                     "none.")
    status: ProjectStatus = Field(default="unknown", description="Lifecycle status reported by the source. Not a "
                                  "release state.")
    stakeholders: tuple[StakeholderAssignment, ...] = Field(default=(), description="Stakeholder roles on the "
                                                            "project; (user, role) pairs are unique.")

    @model_validator(mode="after")
    def _rules(self):
        _unique(((s.user_ref, s.role) for s in self.stakeholders), "stakeholder (user, role) pairs")
        return self


class ErpProjectLine(_Frozen):
    """One project line. Categories keep labor, outsourced labor, vendor services, equipment, materials and travel
    apart; the basis says whether the amount is sell, cost or budget."""

    line_id: UUID = Field(description="Opaque line id, unique in the snapshot.")
    project_id: UUID = Field(description="Project this line belongs to; must be in the snapshot.")
    category: LineCategory = Field(description="Line category.")
    amount: Decimal = Field(ge=0, description="Exact non-negative amount in the line's basis and currency.")
    currency: Currency = Field(description="ISO 4217 currency code.")
    basis: AmountBasis = Field(description="What the amount is: sell, cost or budget. Never mixed in one sum.")

    _amount = field_validator("amount", mode="before")(_exact)


class TimeCardEntry(_Frozen):
    """Hours one user recorded on one project on one day. Actuals, not an estimate or a commitment."""

    entry_id: UUID = Field(description="Opaque time card entry id, unique in the snapshot.")
    project_id: UUID = Field(description="Project the hours were recorded on; must be in the snapshot.")
    user_ref: Handle = Field(description="User who recorded the hours; must be in the snapshot.")
    hours: Decimal = Field(gt=0, le=24, description="Exact hours, above 0 and at most 24.")
    work_date: date = Field(description="Calendar day the work was recorded for.")

    _hours = field_validator("hours", mode="before")(_exact)


class ErpSnapshot(_Frozen):
    """One sanitized extraction. Produced by a private adapter and sanitizer; raw payloads never reach it."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    snapshot_id: UUID = Field(description="Opaque extraction id.")
    source_profile: Handle = Field(description="Opaque handle of the source profile that produced the snapshot.")
    source_version: Handle = Field(description="Opaque handle of the source profile version.")
    captured_at: datetime = Field(description="When the extraction completed (timezone-aware).")
    completeness: Completeness = Field(description="complete, or partial when any page or entity set is missing. A "
                                       "partial snapshot is never planned for migration.")
    projects: tuple[ErpProject, ...] = Field(default=(), max_length=MAX_ROWS, description="Projects; ids unique.")
    lines: tuple[ErpProjectLine, ...] = Field(default=(), max_length=MAX_ROWS, description="Project lines.")
    time_cards: tuple[TimeCardEntry, ...] = Field(default=(), max_length=MAX_ROWS, description="Time card entries.")
    users: tuple[ErpUser, ...] = Field(default=(), max_length=MAX_ROWS, description="Users; handles unique.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        _aware(self.captured_at, "captured_at")
        _unique((p.project_id for p in self.projects), "project ids")
        _unique((line.line_id for line in self.lines), "line ids")
        _unique((t.entry_id for t in self.time_cards), "time card entry ids")
        _unique((u.user_ref for u in self.users), "user handles")
        projects = {p.project_id for p in self.projects}
        users = {u.user_ref for u in self.users}
        if any(line.project_id not in projects for line in self.lines):
            raise ValueError("every line names a project in the snapshot")
        if any(t.project_id not in projects for t in self.time_cards):
            raise ValueError("every time card names a project in the snapshot")
        if any(t.user_ref not in users for t in self.time_cards):
            raise ValueError("every time card names a user in the snapshot")
        if any(s.user_ref not in users for p in self.projects for s in p.stakeholders):
            raise ValueError("every stakeholder names a user in the snapshot")
        return self

    def digest(self) -> str:
        """SHA-256 of the canonical snapshot."""
        return canonical_digest(self.model_dump(mode="json"))


# --- R2: org chart ------------------------------------------------------------------------------------------------

class OrgChartEntry(_Frozen):
    """One person on the org chart. A person is a resource, never an object."""

    person: Handle = Field(description="Opaque person handle, unique on the chart.")
    match_key: Digest = Field(description="Opaque match key from the private sanitizer; compared for equality only.")
    manager: Optional[Handle] = Field(default=None, description="Person handle of the manager; must be on the chart "
                                      "and never the person.")
    region: Optional[Handle] = Field(default=None, description="Opaque region handle.")
    membership: Membership = Field(description="Membership class. Only full_member gets a personal space (R9).")


class OrgChart(_Frozen):
    """A versioned org chart. Declarative data, pinned by its digest."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    chart_id: Handle = Field(description="Opaque handle of the chart.")
    version: PositiveInt = Field(description="Chart version.")
    entries: tuple[OrgChartEntry, ...] = Field(default=(), max_length=MAX_ROWS, description="People; handles unique.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        _unique((e.person for e in self.entries), "person handles")
        people = {e.person for e in self.entries}
        for e in self.entries:
            if e.manager is not None and (e.manager == e.person or e.manager not in people):
                raise ValueError("a manager is another person on the chart")
        return self

    def digest(self) -> str:
        return canonical_digest(self.model_dump(mode="json"))


# --- R3: workspace inventory --------------------------------------------------------------------------------------

class ObservedSpace(_Frozen):
    """One observed workspace space."""

    handle: Handle = Field(description="Opaque space handle.")
    kind: SpaceKind = Field(description="regional, personal, calendar (the master calendar) or other.")
    region: Optional[Handle] = Field(default=None, description="Region of a regional space; null otherwise.")
    owner: Optional[Handle] = Field(default=None, description="Owning person handle of a personal space; null "
                                    "otherwise.")

    @model_validator(mode="after")
    def _rules(self):
        if (self.kind == "regional") != (self.region is not None):
            raise ValueError("exactly the regional spaces carry a region")
        if (self.kind == "personal") != (self.owner is not None):
            raise ValueError("exactly the personal spaces carry an owner")
        return self


class ObservedContainer(_Frozen):
    """One observed task, list or folder and the external key it carries, if any."""

    handle: Handle = Field(description="Opaque container handle.")
    kind: ContainerKind = Field(description="task, list or folder.")
    space: Handle = Field(description="Handle of the space the container is in.")
    external_key: Optional[ExternalReference] = Field(default=None, description="Key the container carries as "
                                                      "typed evidence from the private adapter; never parsed from a "
                                                      "title here.")
    dedicated: bool = Field(default=False, description="True when the adapter showed the list or folder is dedicated "
                            "to one project. Ignored for tasks.")


class WorkspaceInventory(_Frozen):
    """What the workspace looked like when observed. Read-only evidence."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    inventory_id: UUID = Field(description="Opaque observation id.")
    observed_at: datetime = Field(description="When the observation completed (timezone-aware).")
    spaces: tuple[ObservedSpace, ...] = Field(default=(), max_length=MAX_ROWS, description="Spaces; handles unique.")
    containers: tuple[ObservedContainer, ...] = Field(default=(), max_length=MAX_ROWS, description="Containers; "
                                                      "handles unique; each in an observed space.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        _aware(self.observed_at, "observed_at")
        _unique((s.handle for s in self.spaces), "space handles")
        _unique((c.handle for c in self.containers), "container handles")
        spaces = {s.handle for s in self.spaces}
        if any(c.space not in spaces for c in self.containers):
            raise ValueError("every container is in an observed space")
        return self

    def digest(self) -> str:
        return canonical_digest(self.model_dump(mode="json"))


# --- Policies and layout (supplied configuration) -----------------------------------------------------------------

class RoleRule(_Frozen):
    """Grant a level to the person holding a stakeholder role on the project."""

    rule_id: Handle = Field(description="Opaque rule id, unique in the policy.")
    role: Handle = Field(description="Stakeholder role handle the rule applies to.")
    level: AccessLevel = Field(description="Level granted.")


class RegionRule(_Frozen):
    """Grant a level to org chart members in the project's region with a listed membership class."""

    rule_id: Handle = Field(description="Opaque rule id, unique in the policy.")
    memberships: tuple[Membership, ...] = Field(min_length=1, description="Membership classes the rule applies to.")
    level: AccessLevel = Field(description="Level granted.")


class AccessPolicy(_Frozen):
    """Versioned access rules. Default is no access (R4)."""

    policy_id: Handle = Field(description="Opaque policy id.")
    version: PositiveInt = Field(description="Policy version, recorded on every proposal.")
    role_rules: tuple[RoleRule, ...] = Field(default=(), description="Stakeholder role rules.")
    region_rules: tuple[RegionRule, ...] = Field(default=(), description="Region rules.")

    @model_validator(mode="after")
    def _rules(self):
        _unique([r.rule_id for r in self.role_rules] + [r.rule_id for r in self.region_rules], "rule ids")
        return self


class SizingPolicy(_Frozen):
    """Versioned size thresholds (R5). Supplied configuration; the code holds no default."""

    policy_id: Handle = Field(description="Opaque policy id.")
    version: PositiveInt = Field(description="Policy version, recorded on every reading.")
    basis: AmountBasis = Field(description="Only lines in this basis are summed.")
    currency: Currency = Field(description="Only lines in this currency are summed.")
    project_amount: Decimal = Field(ge=0, description="Total at or above which a project is at least a project.")
    project_hours: Decimal = Field(ge=0, description="Hours at or above which a project is at least a project.")
    major_amount: Decimal = Field(ge=0, description="Total at or above which a project can be a major project.")
    major_third_party_share: Decimal = Field(ge=0, le=1, description="Third-party share at or above which a project "
                                             "can be a major project.")

    _exact_fields = field_validator("project_amount", "project_hours", "major_amount", "major_third_party_share",
                                    mode="before")(_exact)


class RegionSpace(_Frozen):
    """The regional space that holds a region's projects."""

    region: Handle = Field(description="Region handle.")
    space: Handle = Field(description="Handle of the regional space.")


class DestinationLayout(_Frozen):
    """Where planned containers go. Supplied configuration; public code never invents a live location."""

    layout_id: Handle = Field(description="Opaque layout id.")
    version: PositiveInt = Field(description="Layout version.")
    calendar_list: Handle = Field(description="Handle of the master calendar list that holds opportunity tasks.")
    regions: tuple[RegionSpace, ...] = Field(default=(), description="Regional spaces; regions unique.")

    @model_validator(mode="after")
    def _rules(self):
        _unique((r.region for r in self.regions), "layout regions")
        return self

    def space_for(self, region: Optional[str]) -> Optional[str]:
        return next((r.space for r in self.regions if r.region == region), None)


# --- Readings and proposals ---------------------------------------------------------------------------------------

class UserMatch(_Frozen):
    """R2 result for one ERP user. A match is evidence, never an authorization."""

    user_ref: Handle = Field(description="ERP user handle.")
    outcome: MatchOutcome = Field(description="See MATCH_OUTCOME_MEANINGS.")
    person: Optional[Handle] = Field(default=None, description="Matched org chart person; set exactly when matched.")
    primary_user: Optional[Handle] = Field(default=None, description="Primary account the user resolves to (itself "
                                           "for a primary); set exactly when matched.")

    @model_validator(mode="after")
    def _rules(self):
        if (self.outcome == "matched") != (self.person is not None) or \
                (self.outcome == "matched") != (self.primary_user is not None):
            raise ValueError("person and primary_user are set exactly when matched")
        return self


class HomeDiscovery(_Frozen):
    """R3 result for one project."""

    project_id: UUID = Field(description="Opaque project id.")
    outcome: DiscoveryOutcome = Field(description="See DISCOVERY_OUTCOME_MEANINGS.")
    home: Optional[Handle] = Field(default=None, description="Container handle of the found home; set exactly when "
                                   "found.")
    home_kind: Optional[ContainerKind] = Field(default=None, description="Kind of the found home.")
    home_space: Optional[Handle] = Field(default=None, description="Space of the found home.")
    candidates: tuple[Handle, ...] = Field(default=(), description="Every qualifying container handle, sorted.")

    @model_validator(mode="after")
    def _rules(self):
        found = self.outcome == "found"
        if found != (self.home is not None) or found != (self.home_kind is not None) or \
                found != (self.home_space is not None):
            raise ValueError("home, kind and space are set exactly when found")
        return self


class AccessProposal(_Frozen):
    """R4 result: one person, one project, one level. A proposal, never a permission change."""

    project_id: UUID = Field(description="Opaque project id.")
    person: Handle = Field(description="Org chart person handle.")
    level: AccessLevel = Field(description="Highest applying level; never none.")
    rule_ids: tuple[Handle, ...] = Field(min_length=1, description="Every applying rule id, sorted.")
    policy_version: PositiveInt = Field(description="AccessPolicy version the proposal was computed under.")


class CategoryTotal(_Frozen):
    """Sum of comparable lines in one category."""

    category: LineCategory = Field(description="Line category.")
    amount: Decimal = Field(ge=0, description="Exact sum in the policy's basis and currency.")
    line_count: int = Field(ge=0, description="Number of lines summed.")


class ResourceHours(_Frozen):
    """Hours one user recorded on the project."""

    user_ref: Handle = Field(description="ERP user handle of the primary account; a secondary account's hours "
                             "are folded into it.")
    hours: Decimal = Field(ge=0, description="Exact sum of hours.")


class SizingReading(_Frozen):
    """R5 result for one project. A reading under a versioned policy, never an approval or a commercial value."""

    project_id: UUID = Field(description="Opaque project id.")
    tier: Optional[Tier] = Field(default=None, description="Tier; null with a reason when it cannot be read.")
    reason: ReasonCode = Field(description="Why this tier, or why none: sized, not_comparable or no_evidence.")
    policy_id: Handle = Field(description="SizingPolicy id.")
    policy_version: PositiveInt = Field(description="SizingPolicy version.")
    basis: AmountBasis = Field(description="Basis of every amount in the reading.")
    currency: Currency = Field(description="Currency of every amount in the reading.")
    totals: tuple[CategoryTotal, ...] = Field(default=(), description="Comparable totals by category, in category "
                                              "order.")
    total_amount: Decimal = Field(ge=0, description="Sum of comparable lines.")
    third_party_amount: Decimal = Field(ge=0, description="Outsourced labor plus vendor services.")
    third_party_share: Decimal = Field(ge=0, le=1, description="third_party_amount / total_amount; 0 when the total "
                                       "is 0.")
    hours: Decimal = Field(ge=0, description="Sum of time card hours.")
    resource_hours: tuple[ResourceHours, ...] = Field(default=(), description="Hours per user, sorted by handle.")
    excluded_lines: int = Field(ge=0, description="Lines in another basis or currency.")
    provisional: bool = Field(description="True when read from a partial snapshot.")
    snapshot_digest: Digest = Field(description="Digest of the snapshot the reading came from.")


# --- R8: registry and dashboard -----------------------------------------------------------------------------------

class RegistryEntry(_Frozen):
    """One project in the central registry."""

    project_id: UUID = Field(description="Opaque project id.")
    region: Optional[Handle] = Field(default=None, description="Region handle.")
    tier: Optional[Tier] = Field(default=None, description="Tier read under the sizing policy.")
    discovery: DiscoveryOutcome = Field(description="Home discovery outcome.")
    home: Optional[Handle] = Field(default=None, description="Current home container handle, when found.")
    home_kind: Optional[ContainerKind] = Field(default=None, description="Current home kind, when found.")
    target_kind: Optional[ContainerKind] = Field(default=None, description="Container kind the tier calls for.")
    tags: tuple[Handle, ...] = Field(default=(), description="Tags, sorted.")


class Registry(_Frozen):
    """The central registry of project tags, with the inputs it was computed from."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    snapshot_digest: Digest = Field(description="Snapshot digest.")
    inventory_digest: Digest = Field(description="Inventory digest.")
    sizing_policy_version: PositiveInt = Field(description="SizingPolicy version.")
    entries: tuple[RegistryEntry, ...] = Field(default=(), description="One entry per snapshot project, sorted by id.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        _unique((e.project_id for e in self.entries), "registry project ids")
        return self

    def digest(self) -> str:
        return canonical_digest(self.model_dump(mode="json"))


class CountCell(_Frozen):
    """One dashboard count."""

    key: tuple[str, ...] = Field(description="Grouping key, for example (region, tier). 'none' stands for null.")
    count: int = Field(ge=0, description="Number of entries.")


class Dashboard(_Frozen):
    """Counts only. No amounts, names or external keys."""

    registry_digest: Digest = Field(description="Digest of the registry the counts came from.")
    by_region_tier: tuple[CountCell, ...] = Field(default=(), description="Entries by (region, tier), sorted.")
    by_discovery: tuple[CountCell, ...] = Field(default=(), description="Entries by discovery outcome, sorted.")
    users_unresolved: int = Field(ge=0, description="ERP users that are unmatched, ambiguous or without a key.")


# --- R7, R9, R10: plan --------------------------------------------------------------------------------------------

class CommandParam(_Frozen):
    """One named command parameter. Values are opaque handles, levels, kinds or digests."""

    name: Handle = Field(description="Parameter name.")
    value: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")] = Field(
        description="Parameter value; opaque tokens only, never free text.")


class PlannedCommand(_Frozen):
    """One content-addressed intent. Planning it changes nothing."""

    command_id: UUID = Field(description="UUIDv5 of the fingerprint (R10).")
    fingerprint: Digest = Field(description="Canonical digest of kind, target, params and depends_on.")
    kind: CommandKind = Field(description="What the destination is asked to do.")
    target: Handle = Field(description="Handle the command acts on, or plan:<id hex> for a planned container.")
    params: tuple[CommandParam, ...] = Field(default=(), description="Parameters, sorted by name; names unique.")
    depends_on: tuple[UUID, ...] = Field(default=(), description="Commands that must be applied first.")
    project_id: Optional[UUID] = Field(default=None, description="Project the command serves, if any.")

    def param(self, name: str) -> Optional[str]:
        return next((p.value for p in self.params if p.name == name), None)


class Finding(_Frozen):
    """Something the plan could not decide. Needs a person; never resolved silently."""

    code: ReasonCode = Field(description="Safe reason code.")
    project_id: Optional[UUID] = Field(default=None, description="Project concerned, if any.")
    subject: Optional[Handle] = Field(default=None, description="Person, user or container concerned, if any.")


class SizingDocument(_Frozen):
    """Rendered sizing document for one project (R6)."""

    project_id: UUID = Field(description="Opaque project id.")
    markdown: str = Field(max_length=200_000, description="Document body. Opaque handles and amounts only.")
    digest: Digest = Field(description="SHA-256 of the UTF-8 body.")


class MigrationPlan(_Frozen):
    """Ordered commands for one region, the inputs they came from and the findings for a person."""

    schema_version: str = Field(default=SCHEMA_VERSION, description="Contract version. Other values are refused.")
    region: Handle = Field(description="Region the plan covers.")
    snapshot_digest: Digest = Field(description="Snapshot digest.")
    chart_digest: Digest = Field(description="Org chart digest.")
    inventory_digest: Digest = Field(description="Inventory digest.")
    access_policy_version: PositiveInt = Field(description="AccessPolicy version.")
    sizing_policy_version: PositiveInt = Field(description="SizingPolicy version.")
    layout_version: PositiveInt = Field(description="DestinationLayout version.")
    commands: tuple[PlannedCommand, ...] = Field(default=(), description="Commands in execution order; ids unique; "
                                                 "a dependency always comes first.")
    documents: tuple[SizingDocument, ...] = Field(default=(), description="Sizing documents the commands attach.")
    findings: tuple[Finding, ...] = Field(default=(), description="Items held for a person.")

    @model_validator(mode="after")
    def _rules(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        seen: set = set()
        for command in self.commands:
            if command.command_id in seen:
                raise ValueError("command ids must be unique")
            if any(d not in seen for d in command.depends_on):
                raise ValueError("a dependency comes before the command that needs it")
            seen.add(command.command_id)
        return self

    def digest(self) -> str:
        return canonical_digest(self.model_dump(mode="json"))


# --- R11: execution -----------------------------------------------------------------------------------------------

class ExecutionAuthority(_Frozen):
    """A recorded human decision releasing exactly one plan for one region. Nothing else is granted."""

    decision_id: UUID = Field(description="Opaque decision id.")
    approver: Handle = Field(description="Opaque handle of the person who decided.")
    plan_digest: Digest = Field(description="Digest of the exact plan released.")
    region: Handle = Field(description="Region released.")
    evidence_ids: tuple[UUID, ...] = Field(min_length=1, description="Evidence the decision rests on; at least one.")
    decided_at: datetime = Field(description="When the decision was made (timezone-aware).")

    @model_validator(mode="after")
    def _rules(self):
        _aware(self.decided_at, "decided_at")
        _unique(self.evidence_ids, "evidence ids")
        return self


class CommandStatus(_Frozen):
    """What the destination reports about a command before anything is written."""

    command_id: UUID = Field(description="Command asked about.")
    outcome: StatusOutcome = Field(description="absent, applied, or unknown when it cannot reconcile.")
    destination_handle: Optional[Handle] = Field(default=None, description="Opaque handle of the effect, when "
                                                 "applied.")


class CommandReceipt(_Frozen):
    """Verified outcome of one command. A receipt is not an approval."""

    command_id: UUID = Field(description="Command the receipt is for.")
    outcome: ReceiptOutcome = Field(description="See RECEIPT_OUTCOME_MEANINGS.")
    destination_handle: Optional[Handle] = Field(default=None, description="Opaque handle of the effect, when "
                                                 "applied or already applied.")
    reason: Optional[ReasonCode] = Field(default=None, description="Safe reason code for a rejection or unknown.")


class ExecutionReport(_Frozen):
    """What one execution run did, in order, and where it stopped."""

    plan_digest: Digest = Field(description="Digest of the plan executed.")
    decision_id: UUID = Field(description="ExecutionAuthority decision id.")
    receipts: tuple[CommandReceipt, ...] = Field(default=(), description="Receipts in command order.")
    replayed: tuple[UUID, ...] = Field(default=(), description="Commands skipped because the ledger already held "
                                       "them.")
    stopped_at: Optional[UUID] = Field(default=None, description="Command at which execution stopped, if it did.")
    stop_reason: Optional[ReasonCode] = Field(default=None, description="Why execution stopped, if it did.")


class DryRunReport(_Frozen):
    """Everything one dry run computed. Read-only: producing it changed nothing anywhere."""

    region: Handle = Field(description="Region planned.")
    matches: tuple[UserMatch, ...] = Field(default=(), description="R2 results, sorted by user handle.")
    discoveries: tuple[HomeDiscovery, ...] = Field(default=(), description="R3 results, sorted by project id.")
    access: tuple[AccessProposal, ...] = Field(default=(), description="R4 proposals, sorted by project and person.")
    readings: tuple[SizingReading, ...] = Field(default=(), description="R5 readings, sorted by project id.")
    registry: Registry = Field(description="R8 registry.")
    dashboard: Dashboard = Field(description="R8 dashboard.")
    plan: MigrationPlan = Field(description="R7, R9 and R10 plan for the region.")


CONTRACTS = (StakeholderAssignment, ErpUser, ErpProject, ErpProjectLine, TimeCardEntry, ErpSnapshot, OrgChartEntry,
             OrgChart, ObservedSpace, ObservedContainer, WorkspaceInventory, RoleRule, RegionRule, AccessPolicy,
             SizingPolicy, RegionSpace, DestinationLayout, UserMatch, HomeDiscovery, AccessProposal, CategoryTotal,
             ResourceHours, SizingReading, RegistryEntry, Registry, CountCell, Dashboard, CommandParam,
             PlannedCommand, Finding, SizingDocument, MigrationPlan, ExecutionAuthority, CommandStatus,
             CommandReceipt, ExecutionReport, DryRunReport)
