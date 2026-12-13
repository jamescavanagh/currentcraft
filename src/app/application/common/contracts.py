"""Shared Pydantic base for frozen, closed contracts (0.9.9: moved out of simulation.contracts).

``simulation.contracts`` re-exports ``_Frozen`` for one release so external imports keep working.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class _Frozen(BaseModel):
    """Closed model whose fields cannot be reassigned: unknown fields are rejected.

    Frozen at the top level only. A ``dict`` or ``list`` field can still be changed in place, and an instance that
    holds one is not hashable. For an observation that must not change, hold
    ``app.application.common.safeguards.Snapshot.of(model.model_dump(mode="json"))``, or compare
    ``canonical_digest`` values.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
