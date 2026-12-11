"""V1 capture proposal. Sources, invariants and open decisions: docs/domain/V1_DOMAIN.md."""
from typing import ClassVar, Literal
from pydantic import Field, model_serializer
from app.domain.shared.facts import Fact, unknown
from app.domain.shared.identity import EmployeeId, OfficeId
from app.domain.workforce.resource import Resource


class Employee(Resource):
    """Employee resource; never a subtype of third-party Contributor."""
    SOURCE_CLASS: ClassVar[str] = 'Employee'
    kind: Literal["employee"] = "employee"
    employment_kind: Fact[Literal["full_time", "part_time", "temporary"]] = Field(default_factory=unknown)
    office_id: Fact[OfficeId] = Field(default_factory=unknown, description="Opaque office ID in the deployment registry.")
    manager_employee_id: Fact[EmployeeId] = Field(default_factory=unknown, description="Direct reporting manager's Employee ID; does not grant authority.")

    @model_serializer(mode="wrap")
    def omit_default_placement(self, handler):
        payload = handler(self)
        # Canonical by content, not construction history: a default unknown is omitted
        # whether it was passed explicitly or not, so equal Employees serialize, digest
        # and replay identically and pre-placement payloads stay byte-stable.
        for name in _PLACEMENT_FIELDS:
            if _is_default_unknown(getattr(self, name)):
                payload.pop(name, None)
        return payload


_PLACEMENT_FIELDS = ("office_id", "manager_employee_id")
_DEFAULT_UNKNOWN = unknown()


def _is_default_unknown(value: Fact) -> bool:
    """True only for the unreasoned default; reasoned unknowns and known facts are kept."""
    return (value.value is None and value.epistemic_status == _DEFAULT_UNKNOWN["epistemic_status"]
            and value.missing_reason == _DEFAULT_UNKNOWN["missing_reason"] and not value.evidence_ids)
