"""Workspace plan adapters for synthetic and local use: JSON fixture sources, a JSON registry store and an
in-memory destination. Design source: docs/architecture/WORKSPACE_PLAN.md. Live ERP and workspace adapters are private.
"""

from .json_sources import FixtureBundle, JsonRegistryStore, load_bundle  # noqa: F401
from .memory_destination import InMemoryDestination  # noqa: F401
