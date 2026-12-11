"""Bounded, read-only, hash-pinned snapshot storage. No file/network/database access.

The decoder is supplied by the composition root. This generic infrastructure adapter
therefore does not depend on PR3's dashboard contract or invent baseline records.
A byte digest verifies the supplied artifact, not the truth or authority of its source.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
from typing import Callable, Generic, TypeVar

T = TypeVar('T')


class SnapshotArtifactError(ValueError):
    """Sanitized corruption, bounds or duplicate identity error; never raw content."""


@dataclass(frozen=True)
class SnapshotAsset:
    payload: bytes
    expected_sha256: str


class PinnedSnapshotProvider(Generic[T]):
    """Immutable bytes behind an explicit decoder. Same ID cannot hide a new revision.

    Rebuild the provider with a new reviewed artifact set to change revisions. get()
    reconstructs a fresh result, so even a caller bypassing a model's frozen flag cannot
    mutate another request's baseline. No I/O occurs at construction or retrieval.
    """

    def __init__(self, assets: tuple[SnapshotAsset, ...], *, decode: Callable[[bytes], T],
                 identity: Callable[[T], str], max_asset_bytes: int = 1_048_576,
                 max_total_bytes: int = 16_777_216, max_assets: int = 128):
        if any(type(n) is not int or n < 1 for n in (max_asset_bytes,max_total_bytes,max_assets)):
            raise SnapshotArtifactError('invalid snapshot limits')
        if not isinstance(assets,tuple) or len(assets)>max_assets:
            raise SnapshotArtifactError('snapshot asset count exceeded')
        if any(not isinstance(a,SnapshotAsset) or type(a.payload) is not bytes for a in assets):
            raise SnapshotArtifactError('immutable byte assets required')
        if any(len(a.payload)>max_asset_bytes for a in assets) or sum(len(a.payload) for a in assets)>max_total_bytes:
            raise SnapshotArtifactError('snapshot byte budget exceeded')
        values={};digests={}
        for asset in assets:
            expected=asset.expected_sha256
            if not isinstance(expected,str) or len(expected)!=64 or any(c not in '0123456789abcdef' for c in expected):
                raise SnapshotArtifactError('invalid snapshot digest')
            if not hmac.compare_digest(hashlib.sha256(asset.payload).hexdigest(),expected):
                raise SnapshotArtifactError('snapshot checksum mismatch')
            try:
                value=decode(asset.payload)
                key=identity(value)
            except Exception:
                raise SnapshotArtifactError('snapshot decoding failed') from None
            if not isinstance(key,str) or not key:
                raise SnapshotArtifactError('invalid snapshot identity')
            if key in values:
                # Even an identical duplicate is rejected: no silent precedence rules.
                raise SnapshotArtifactError('duplicate snapshot identity')
            values[key]=asset.payload;digests[key]=expected
        self.__payloads=values;self.__digests=digests
        self.__decode=decode;self.__identity=identity

    def get(self, key: str) -> T | None:
        payload=self.__payloads.get(key)
        if payload is None:return None
        try:
            value=self.__decode(payload)
            if self.__identity(value)!=key:
                raise SnapshotArtifactError('snapshot decoder identity changed')
            return value
        except Exception:
            raise SnapshotArtifactError('snapshot decoding failed') from None

    def artifact_digest(self, key: str) -> str | None:
        """Transport artifact hash, intentionally separate from declared source_digest."""
        return self.__digests.get(key)

    def __len__(self):return len(self.__payloads)
