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
    def preserve_legacy_omissions(self, handler):
        payload = handler(self)
        # Preserve historical payload equality on same-version replays.
        for name in ("office_id", "manager_employee_id"):
            if name not in self.model_fields_set:
                payload.pop(name, None)
        return payload
