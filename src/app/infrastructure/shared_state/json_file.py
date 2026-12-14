"""A shared-state store in one JSON file: atomic replace, and compare-and-swap under an advisory lock.

Claimed for a local POSIX file system only. Not claimed: network shares, sync-client folders, or any file system
where rename is not atomic or advisory locks are not honoured between hosts. The file is plain JSON with sorted
keys, so a participant can read it without this package; it must never write it directly.
"""
from __future__ import annotations

import json
import os
import secrets
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX platform
    fcntl = None

from app.application.shared_state.contracts import SharedStateDocument
from app.application.shared_state.ports import CorruptState, DocumentTooLarge, StaleDocument
from app.application.shared_state.services import check_successor, encode_document


class JsonFileStateStore:
    """One JSON file is the authority for the document.

    ``commit`` writes a temporary file beside the target, flushes it to disk and renames it over the target, so a
    reader sees the old document or the new one and never a partial one. The lock is released by the operating
    system when the process ends, so a crash cannot leave the store locked.
    """

    def __init__(self, path, *, max_bytes: int = 4 * 1_048_576):
        if fcntl is None:  # pragma: no cover - non-POSIX platform
            raise RuntimeError("JsonFileStateStore needs POSIX advisory locks")
        if type(max_bytes) is not int or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer")
        self._path = Path(path)
        self._lock_path = self._path.with_name(self._path.name + ".lock")
        self._max_bytes = max_bytes

    def load(self) -> Optional[SharedStateDocument]:
        try:
            with open(self._path, "rb") as stream:
                raw = stream.read(self._max_bytes + 1)
        except FileNotFoundError:
            return None
        if len(raw) > self._max_bytes:
            raise CorruptState("state file exceeds its byte budget")
        try:
            return SharedStateDocument.model_validate_json(raw)
        except ValueError:
            raise CorruptState("state file is not a valid shared-state document") from None

    def commit(self, document: SharedStateDocument, *, expected_version: int) -> None:
        encode_document(document)
        text = json.dumps(document.model_dump(mode="json"), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        data = text.encode("utf-8")
        if len(data) > self._max_bytes:
            raise DocumentTooLarge("document exceeds the store's byte budget")
        with self._exclusive():
            check_successor(self.load(), document, expected_version)
            self._replace(data)

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        descriptor = os.open(self._lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise StaleDocument("another writer holds the store") from None
            yield
        finally:
            os.close(descriptor)

    def _replace(self, data: bytes) -> None:
        temporary = self._path.with_name(f".{self._path.name}.{secrets.token_hex(8)}.tmp")
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        directory = os.open(self._path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
