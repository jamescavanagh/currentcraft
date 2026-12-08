"""Generic allowlist sanitizer at the private/public source boundary. No I/O, credentials or private mappings.

Design: docs/architecture/PUBLIC_SOURCE_SANITIZER.md. A private source adapter supplies raw rows, versioned rules and an
opaque-identity resolver at composition time. This module only enforces the allowlist, exact value semantics and
controlled failure codes. It is not a secret detector: what passes is exactly what the private rules allow.
"""
from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re
from typing import Literal, Mapping, Optional, Protocol, Sequence, runtime_checkable
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, ValidationError, model_validator

from .contracts import Frozen, PublicSourceRecord

FailureCode = Literal["invalid_row", "unexpected_field", "missing_required_field", "missing_mapping",
                      "mapping_unavailable", "invalid_amount", "invalid_currency", "invalid_time",
                      "invalid_record", "duplicate_source", "batch_too_large"]
Role = Literal["row", "source_key", "evidence_key", "project_key", "category", "amount", "currency", "time"]
Category = Literal["hourly_labor", "lump_sum_labor", "product", "outsourced_labor", "integration_material"]
Namespace = Literal["source", "project", "evidence"]

_FIELD = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_EXACT = re.compile(r"^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_LA = ZoneInfo("America/Los_Angeles")
MAX_RAW_TEXT = 512
MAX_ROW_FIELDS = 256
MAX_BATCH = 100_000


@runtime_checkable
class OpaqueIdResolver(Protocol):
    """Private crosswalk from a raw source key to a stable opaque public UUID. None means no approved mapping."""

    def resolve(self, namespace: Namespace, raw_key: str) -> Optional[UUID]: ...


class SanitizerRules(Frozen):
    """Versioned private configuration naming which raw fields may cross. Construct in private composition only."""

    rules_version: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._:-]+$")
    source_key_field: str
    evidence_key_field: str
    category_field: str
    category_map: dict[str, Category] = Field(min_length=1, repr=False)
    project_key_field: Optional[str] = None
    amount_field: Optional[str] = None
    currency_field: Optional[str] = None
    unit: Optional[Literal["hour", "each", "source_currency"]] = None
    timestamp_field: Optional[str] = None
    date_field: Optional[str] = None
    ignored_fields: frozenset[str] = Field(default=frozenset(), repr=False)

    def mapped_fields(self) -> frozenset[str]:
        return frozenset(f for f in (self.source_key_field, self.evidence_key_field, self.category_field,
                                     self.project_key_field, self.amount_field, self.currency_field,
                                     self.timestamp_field, self.date_field) if f is not None)

    @model_validator(mode="after")
    def _consistent(self):
        mapped = [f for f in (self.source_key_field, self.evidence_key_field, self.category_field,
                              self.project_key_field, self.amount_field, self.currency_field,
                              self.timestamp_field, self.date_field) if f is not None]
        if any(not _FIELD.fullmatch(f) for f in (*mapped, *self.ignored_fields)):
            raise ValueError("field names must be short identifiers")
        if len(set(mapped)) != len(mapped) or set(mapped) & set(self.ignored_fields):
            raise ValueError("each raw field has exactly one role")
        if any(not code or code != code.strip() or len(code) > MAX_RAW_TEXT for code in self.category_map):
            raise ValueError("category codes must be non-empty and trimmed")
        if self.amount_field is not None and self.unit is None:
            raise ValueError("an amount needs a declared unit")
        if self.unit == "source_currency" and (self.amount_field is None or self.currency_field is None):
            raise ValueError("currency amounts need amount and currency fields")
        if self.currency_field is not None and self.unit != "source_currency":
            raise ValueError("a currency field belongs to source_currency amounts")
        return self


class SanitizeFailure(Frozen):
    """Controlled failure. Carries a code and a public role, never a raw value or raw field name."""

    code: FailureCode
    role: Optional[Role] = None
    rules_version: str


class SanitizeResult(Frozen):
    record: Optional[PublicSourceRecord] = None
    failure: Optional[SanitizeFailure] = None

    @model_validator(mode="after")
    def _xor(self):
        if (self.record is None) == (self.failure is None):
            raise ValueError("a result is a record or a failure, exactly one")
        return self


class SanitizeBatch(Frozen):
    """All-or-nothing extraction result. A failure carries the zero-based row index and no records."""

    rules_version: str
    records: tuple[PublicSourceRecord, ...] = ()
    failure: Optional[SanitizeFailure] = None
    failed_index: Optional[int] = Field(default=None, ge=0)
    content_digest: Optional[str] = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _shape(self):
        if self.failure is None:
            if self.failed_index is not None or self.content_digest != canonical_digest(self.records):
                raise ValueError("successful batch needs its canonical digest and no failed index")
        elif self.records or self.content_digest is not None:
            raise ValueError("failed batch publishes no records")
        return self


class _Fail(Exception):
    def __init__(self, code: FailureCode, role: Optional[Role]):
        super().__init__(code)
        self.code, self.role = code, role


def canonical_digest(records: Sequence[PublicSourceRecord]) -> str:
    """SHA-256 over the ordered public payload only; suitable for ExtractionManifest.content_digest."""
    body = [r.model_dump(mode="json") for r in records]
    return sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _present(row: Mapping[str, object], field: Optional[str]) -> bool:
    if field is None or field not in row:
        return False
    value = row[field]
    return value is not None and not (isinstance(value, str) and not value.strip())


def _text(row, field, role) -> Optional[str]:
    if not _present(row, field):
        return None
    value = row[field]
    if not isinstance(value, str) or len(value) > MAX_RAW_TEXT:
        raise _Fail("invalid_row", role)
    return value.strip()


def _identity(row, field, namespace: Namespace, role: Role, resolver, *, required: bool) -> Optional[UUID]:
    key = _text(row, field, role)
    if key is None:
        if required:
            raise _Fail("missing_required_field", role)
        return None
    try:
        value = resolver.resolve(namespace, key)
    except Exception:
        raise _Fail("mapping_unavailable", role) from None
    if value is None:
        raise _Fail("missing_mapping", role)
    if not isinstance(value, UUID) or value.int == 0:
        raise _Fail("mapping_unavailable", role)
    return value


def _amount(row, field) -> Optional[Decimal]:
    if not _present(row, field):
        return None
    value = row[field]
    if isinstance(value, (bool, float)):
        raise _Fail("invalid_amount", "amount")
    try:
        if isinstance(value, int):
            amount = Decimal(value)
        elif isinstance(value, Decimal):
            amount = value
        elif isinstance(value, str) and len(value) <= 64 and _EXACT.fullmatch(value.strip()):
            amount = Decimal(value.strip())
        else:
            raise _Fail("invalid_amount", "amount")
    except InvalidOperation:
        raise _Fail("invalid_amount", "amount") from None
    if not amount.is_finite() or len(amount.as_tuple().digits) > 38:
        raise _Fail("invalid_amount", "amount")
    return amount


def _timestamp(row, field) -> Optional[datetime]:
    if not _present(row, field):
        return None
    value = row[field]
    if isinstance(value, str) and len(value) <= 64:
        try:
            value = datetime.fromisoformat(value.strip())
        except ValueError:
            raise _Fail("invalid_time", "time") from None
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise _Fail("invalid_time", "time")
    return value


def _date(row, field) -> Optional[date]:
    if not _present(row, field):
        return None
    value = row[field]
    if isinstance(value, datetime):
        raise _Fail("invalid_time", "time")
    if isinstance(value, str) and _DATE.fullmatch(value.strip()):
        try:
            value = date.fromisoformat(value.strip())
        except ValueError:
            raise _Fail("invalid_time", "time") from None
    if not isinstance(value, date):
        raise _Fail("invalid_time", "time")
    return value


def sanitize(row: Mapping[str, object], rules: SanitizerRules, resolver: OpaqueIdResolver) -> SanitizeResult:
    """Build one PublicSourceRecord from an allowlist, or return a controlled failure. Never echoes raw input."""
    try:
        if not isinstance(row, Mapping) or len(row) > MAX_ROW_FIELDS or any(not isinstance(k, str) for k in row):
            raise _Fail("invalid_row", "row")
        if not set(row) <= rules.mapped_fields() | rules.ignored_fields:
            raise _Fail("unexpected_field", "row")
        source_id = _identity(row, rules.source_key_field, "source", "source_key", resolver, required=True)
        evidence_id = _identity(row, rules.evidence_key_field, "evidence", "evidence_key", resolver, required=True)
        project_id = _identity(row, rules.project_key_field, "project", "project_key", resolver, required=False)
        raw_category = _text(row, rules.category_field, "category")
        if raw_category is None:
            raise _Fail("missing_required_field", "category")
        category = rules.category_map.get(raw_category)
        if category is None:
            raise _Fail("missing_mapping", "category")
        amount = _amount(row, rules.amount_field)
        currency = _text(row, rules.currency_field, "currency")
        if currency is not None and not _CURRENCY.fullmatch(currency):
            raise _Fail("invalid_currency", "currency")
        if rules.unit == "source_currency" and amount is not None and currency is None:
            raise _Fail("invalid_currency", "currency")
        stamp, day = _timestamp(row, rules.timestamp_field), _date(row, rules.date_field)
        if stamp is not None:
            occurred, original, precision = stamp, None, "source_timestamp"
        elif day is not None:
            occurred, original, precision = datetime.combine(day, time(9, 0), tzinfo=_LA), day, "source_date_assigned"
        else:
            occurred, original, precision = None, None, "unknown"
        try:
            record = PublicSourceRecord(source_id=source_id, project_id=project_id, evidence_id=evidence_id,
                                        category=category, amount=amount, currency=currency,
                                        unit=rules.unit if amount is not None else None, occurred_at=occurred,
                                        original_date=original, date_precision=precision)
        except ValidationError:
            raise _Fail("invalid_record", None) from None
        return SanitizeResult(record=record)
    except _Fail as failure:
        return SanitizeResult(failure=SanitizeFailure(code=failure.code, role=failure.role,
                                                      rules_version=rules.rules_version))


def sanitize_all(rows: Sequence[Mapping[str, object]], rules: SanitizerRules, resolver: OpaqueIdResolver) -> SanitizeBatch:
    """All rows or none. One public source identity appears at most once per extraction."""
    def failed(code: FailureCode, role: Optional[Role], index: Optional[int]) -> SanitizeBatch:
        return SanitizeBatch(rules_version=rules.rules_version, failed_index=index,
                             failure=SanitizeFailure(code=code, role=role, rules_version=rules.rules_version))
    if len(rows) > MAX_BATCH:
        return failed("batch_too_large", None, None)
    records, seen = [], set()
    for index, row in enumerate(rows):
        result = sanitize(row, rules, resolver)
        if result.failure is not None:
            return failed(result.failure.code, result.failure.role, index)
        if result.record.source_id in seen:
            return failed("duplicate_source", "source_key", index)
        seen.add(result.record.source_id)
        records.append(result.record)
    return SanitizeBatch(rules_version=rules.rules_version, records=tuple(records),
                         content_digest=canonical_digest(records))


__all__ = ["OpaqueIdResolver", "SanitizerRules", "SanitizeFailure", "SanitizeResult", "SanitizeBatch",
           "canonical_digest", "sanitize", "sanitize_all"]
