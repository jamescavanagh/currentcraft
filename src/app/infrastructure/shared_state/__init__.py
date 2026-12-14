"""Shared-state adapters: a JSON file store, a backup on the persistence ports, and in-memory stand-ins."""

from .json_file import JsonFileStateStore  # noqa: F401
from .memory import MemoryChannel, MemoryStateBackup, MemoryStateStore  # noqa: F401
from .persistence_backup import AGGREGATE_TYPE, PAYLOAD_SCHEMA, AggregateStateBackup  # noqa: F401
