"""V1 capture proposal. Sources, invariants and open decisions: docs/domain/V1_DOMAIN.md."""
from typing import ClassVar, Literal
from pydantic import Field, model_serializer
from app.domain.versioning import VersionedEntity
from app.domain.shared.facts import Fact, unknown
from app.domain.shared.identity import Text
from app.domain.shared.facts import TimeWindow
from app.domain.shared.quantities import Quantity


class Project(VersionedEntity):
    """Project identity, separate from its source business number."""
    SOURCE_CLASS: ClassVar[str] = 'Project'
    kind: Literal["project"] = "project"
    name: Fact[Text] = Field(default_factory=unknown)
    project_size: Fact[Text] = Field(
        default_factory=unknown,
        description="Source-reported project size label or explicit unknown; not a derived complexity tier or commercial amount.",
    )
    baseline_window: Fact[TimeWindow] = Field(default_factory=unknown)
    actual_window: Fact[TimeWindow] = Field(default_factory=unknown)
    estimated_effort: Fact[Quantity] = Field(default_factory=unknown)

    @model_serializer(mode="wrap")
    def omit_default_project_size(self, handler):
        payload = handler(self)
        size = self.project_size
        # Default absence must replay as the same persisted Project payload.
        if (size.value is None and size.epistemic_status == "unknown"
                and size.missing_reason == unknown()["missing_reason"] and not size.evidence_ids):
            payload.pop("project_size", None)
        return payload
