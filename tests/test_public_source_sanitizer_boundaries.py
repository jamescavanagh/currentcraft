"""Boundary cases for the allowlist PublicSourceSanitizer. Synthetic rules and rows only."""
from datetime import datetime, timezone
from decimal import Decimal
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from app.application.p4 import sanitizer as module
from app.application.p4.sanitizer import (SanitizeBatch, SanitizeFailure, SanitizeResult, SanitizerRules,
                                          canonical_digest, sanitize, sanitize_all)
from tests.test_public_source_sanitizer import CANARY, DROP, RULES, Resolver, row


class RuleValidationTests(unittest.TestCase):
    def rules(self, **changes):
        return SanitizerRules(**{**RULES.model_dump(), **changes})

    def test_field_names_must_be_short_identifiers(self):
        for change in ({"source_key_field": "raw key"}, {"ignored_fields": frozenset({"x" * 65})}):
            with self.subTest(change=sorted(change)), self.assertRaisesRegex(ValidationError, "short identifiers"):
                self.rules(**change)

    def test_category_codes_must_be_trimmed(self):
        with self.assertRaisesRegex(ValidationError, "trimmed"):
            self.rules(category_map={" MAT": "product"})

    def test_source_currency_requires_a_currency_field(self):
        with self.assertRaisesRegex(ValidationError, "currency fields"):
            self.rules(unit="source_currency", currency_field=None)

    def test_repr_hides_ignored_field_names_and_category_codes(self):
        text = repr(RULES)
        self.assertNotIn("memo", text)
        self.assertNotIn(CANARY, text)


class RowBoundaryTests(unittest.TestCase):
    def failure(self, result):
        self.assertIsNone(result.record)
        self.assertNotIn(CANARY, result.model_dump_json())
        return result.failure.code, result.failure.role

    def test_oversized_or_non_text_keys_fail_without_echo(self):
        self.assertEqual(self.failure(sanitize(row(key=CANARY + "x" * 512), RULES, Resolver())),
                         ("invalid_row", "source_key"))
        self.assertEqual(self.failure(sanitize(row(key=7), RULES, Resolver())), ("invalid_row", "source_key"))

    def test_row_field_count_is_bounded(self):
        wide = {f"f{n}": "x" for n in range(module.MAX_ROW_FIELDS + 1)}
        self.assertEqual(self.failure(sanitize(wide, RULES, Resolver())), ("invalid_row", "row"))

    def test_missing_category_is_a_required_field(self):
        self.assertEqual(self.failure(sanitize(row(kind=DROP), RULES, Resolver())),
                         ("missing_required_field", "category"))

    def test_amount_precision_is_bounded(self):
        self.assertEqual(self.failure(sanitize(row(qty="1" * 39), RULES, Resolver())), ("invalid_amount", "amount"))
        self.assertEqual(sanitize(row(qty="1" * 38), RULES, Resolver()).record.amount, Decimal("1" * 38))

    def test_impossible_or_non_date_values_fail(self):
        for bad in ("2026-02-30", 20260101):
            with self.subTest(bad=bad):
                self.assertEqual(self.failure(sanitize(row(at=DROP, day=bad), RULES, Resolver())),
                                 ("invalid_time", "time"))

    def test_aware_datetime_objects_are_kept_as_observed(self):
        stamp = datetime(2026, 7, 1, 17, 0, tzinfo=timezone.utc)
        record = sanitize(row(at=stamp), RULES, Resolver()).record
        self.assertEqual((record.occurred_at, record.date_precision), (stamp, "source_timestamp"))

    def test_record_validation_failure_is_sanitized(self):
        with patch.object(module, "PublicSourceRecord", side_effect=lambda **_: SanitizeResult()):
            self.assertEqual(self.failure(sanitize(row(), RULES, Resolver())), ("invalid_record", None))


class ResultShapeTests(unittest.TestCase):
    def test_result_is_exactly_one_of_record_or_failure(self):
        record = sanitize(row(), RULES, Resolver()).record
        failure = SanitizeFailure(code="invalid_row", role="row", rules_version="synthetic-1")
        for kwargs in ({}, {"record": record, "failure": failure}):
            with self.subTest(keys=sorted(kwargs)), self.assertRaisesRegex(ValidationError, "exactly one"):
                SanitizeResult(**kwargs)

    def test_batch_shape_rejects_wrong_digest_and_published_failures(self):
        records = (sanitize(row(), RULES, Resolver()).record,)
        with self.assertRaisesRegex(ValidationError, "canonical digest"):
            SanitizeBatch(rules_version="synthetic-1", records=records, content_digest="0" * 64)
        failure = SanitizeFailure(code="invalid_row", role="row", rules_version="synthetic-1")
        with self.assertRaisesRegex(ValidationError, "publishes no records"):
            SanitizeBatch(rules_version="synthetic-1", records=records, failure=failure, failed_index=0)

    def test_batch_size_is_bounded_before_any_row_is_read(self):
        with patch.object(module, "MAX_BATCH", 1):
            batch = sanitize_all([row(), {"unread": CANARY}], RULES, Resolver())
        self.assertEqual((batch.failure.code, batch.failed_index, batch.records), ("batch_too_large", None, ()))

    def test_digest_is_order_sensitive_and_repeatable(self):
        first = sanitize(row(), RULES, Resolver()).record
        second = sanitize(row(key=f"{CANARY}-2"), RULES, Resolver()).record
        self.assertEqual(canonical_digest((first, second)), canonical_digest((first, second)))
        self.assertNotEqual(canonical_digest((first, second)), canonical_digest((second, first)))


if __name__ == "__main__":
    unittest.main()
