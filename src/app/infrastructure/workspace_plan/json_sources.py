"""Read a synthetic workspace plan bundle from one JSON file, and keep the registry in a JSON file.

A bundle holds the snapshot, org chart, inventory, policies and layout as their contract JSON. Every part is validated
by its contract; an invalid file raises before any rule runs. These are fixture and local adapters, not a live source.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.application.workspace_plan.contracts import (AccessPolicy, DestinationLayout, ErpSnapshot, OrgChart,
                                                       Registry, SizingPolicy, WorkspaceInventory)

PARTS = ("snapshot", "org_chart", "inventory", "access_policy", "sizing_policy", "layout")


@dataclass(frozen=True)
class FixtureBundle:
    """Validated bundle. ``erp``, ``charts`` and ``observer`` satisfy the source ports."""

    snapshot: ErpSnapshot
    org_chart: OrgChart
    inventory: WorkspaceInventory
    access_policy: AccessPolicy
    sizing_policy: SizingPolicy
    layout: DestinationLayout

    def extract(self) -> ErpSnapshot:
        return self.snapshot

    def load(self) -> OrgChart:
        return self.org_chart

    def observe(self) -> WorkspaceInventory:
        return self.inventory


def load_bundle(path: Path) -> FixtureBundle:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    missing = [p for p in PARTS if p not in data]
    extra = sorted(set(data) - set(PARTS))
    if missing or extra:
        raise ValueError("bundle parts must be exactly: " + ", ".join(PARTS))
    return FixtureBundle(snapshot=ErpSnapshot.model_validate(data["snapshot"]),
                         org_chart=OrgChart.model_validate(data["org_chart"]),
                         inventory=WorkspaceInventory.model_validate(data["inventory"]),
                         access_policy=AccessPolicy.model_validate(data["access_policy"]),
                         sizing_policy=SizingPolicy.model_validate(data["sizing_policy"]),
                         layout=DestinationLayout.model_validate(data["layout"]))


class JsonRegistryStore:
    """Registry in one JSON file, replaced atomically. Returns the registry digest on save."""

    def __init__(self, path: Path):
        self._path = Path(path)

    def save(self, registry: Registry) -> str:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=".registry-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(registry.model_dump_json(indent=2))
            os.replace(tmp, self._path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        return registry.digest()

    def load(self) -> Optional[Registry]:
        if not self._path.exists():
            return None
        return Registry.model_validate_json(self._path.read_text(encoding="utf-8"))
