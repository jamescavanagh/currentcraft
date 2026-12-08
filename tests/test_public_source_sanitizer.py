"""Synthetic conformance cases for the allowlist PublicSourceSanitizer. No private data, mappings or services."""
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from app.application.p4.sanitizer import OpaqueIdResolver, SanitizerRules, canonical_digest, sanitize, sanitize_all

CANARY = "RAW-CANARY"
DROP = object()
SRC, SRC2, EVD, PRJ = UUID(int=11), UUID(int=21), UUID(int=12), UUID(int=13)


class Resolver:
    def __init__(self, fail=False, bad=False):
        self.fail, self.bad = fail, bad
        self.table = {("source", f"{CANARY}-1"): SRC, ("source", f"{CANARY}-2"): SRC2,
                      ("evidence", f"{CANARY}-doc"): EVD, ("project", f"{CANARY}-job"): PRJ}

    def resolve(self, namespace, raw_key):
        if self.fail:
            raise RuntimeError(f"upstream error {CANARY}")
        return "not-a-uuid" if self.bad else self.table.get((namespace, raw_key))


RULES = SanitizerRules(rules_version="synthetic-1", source_key_field="key", evidence_key_field="doc",
                       project_key_field="job", category_field="kind",
                       category_map={f"{CANARY}-labor": "hourly_labor", "MAT": "product"},
                       amount_field="qty", unit="hour", timestamp_field="at", date_field="day",
                       ignored_fields=frozenset({"memo"}))
MONEY = SanitizerRules(rules_version="synthetic-money-1", source_key_field="key", evidence_key_field="doc",
                       category_field="kind", category_map={"MAT": "product"}, amount_field="amt",
                       currency_field="cur", unit="source_currency")


def row(**changes):
    base = {"key": f"{CANARY}-1", "doc": f"{CANARY}-doc", "job": f"{CANARY}-job", "kind": f"{CANARY}-labor",
            "qty": "7.50", "at": "2026-07-01T10:00:00-07:00", "memo": f"{CANARY} free-text description"}
    base.update(changes)
    return {k: v for k, v in base.items() if v is not DROP}


class SanitizerConformance(unittest.TestCase):
    def assert_failed(self, result, code, role=None):
        self.assertIsNone(result.record)
        self.assertEqual((result.failure.code, result.failure.role), (code, role))
        self.assertNotIn(CANARY, result.model_dump_json())

    def test_allowlisted_record_is_exact_and_source_free(self):
        self.assertIsInstance(Resolver(), OpaqueIdResolver)
        rec = sanitize(row(), RULES, Resolver()).record
        self.assertEqual((rec.source_id, rec.evidence_id, rec.project_id, rec.category), (SRC, EVD, PRJ, "hourly_labor"))
        self.assertEqual((rec.amount, rec.unit, rec.date_precision), (Decimal("7.50"), "hour", "source_timestamp"))
        self.assertNotIn(CANARY, rec.model_dump_json())
        self.assertNotIn(CANARY, repr(RULES))

    def test_unexpected_field_fails_closed_without_echo(self):
        self.assert_failed(sanitize(row(part_number=CANARY), RULES, Resolver()), "unexpected_field", "row")
        self.assert_failed(sanitize({**row(), 7: CANARY}, RULES, Resolver()), "invalid_row", "row")

    def test_amounts_are_exact_decimals_only(self):
        self.assertEqual(sanitize(row(qty=7), RULES, Resolver()).record.amount, Decimal(7))
        self.assertEqual(sanitize(row(qty=DROP), RULES, Resolver()).record.unit, None)
        for bad in (7.5, True, "1e3", "NaN", "Infinity", "7,50", Decimal("NaN"), [7]):
            with self.subTest(bad=bad):
                self.assert_failed(sanitize(row(qty=bad), RULES, Resolver()), "invalid_amount", "amount")

    def test_missing_and_unavailable_mappings(self):
        self.assert_failed(sanitize(row(kind="UNKNOWN"), RULES, Resolver()), "missing_mapping", "category")
        self.assert_failed(sanitize(row(key=f"{CANARY}-9"), RULES, Resolver()), "missing_mapping", "source_key")
        self.assert_failed(sanitize(row(key=DROP), RULES, Resolver()), "missing_required_field", "source_key")
        self.assert_failed(sanitize(row(), RULES, Resolver(fail=True)), "mapping_unavailable", "source_key")
        self.assert_failed(sanitize(row(), RULES, Resolver(bad=True)), "mapping_unavailable", "source_key")
        self.assertIsNone(sanitize(row(job=DROP), RULES, Resolver()).record.project_id)

    def test_date_only_is_assigned_9am_los_angeles_with_its_offset(self):
        summer = sanitize(row(at=DROP, day="2026-07-01"), RULES, Resolver()).record
        winter = sanitize(row(at=DROP, day=date(2026, 1, 15)), RULES, Resolver()).record
        self.assertEqual((summer.date_precision, summer.original_date), ("source_date_assigned", date(2026, 7, 1)))
        self.assertEqual((summer.occurred_at.hour, summer.occurred_at.utcoffset()), (9, timedelta(hours=-7)))
        self.assertEqual(winter.occurred_at.utcoffset(), timedelta(hours=-8))
        self.assert_failed(sanitize(row(at=DROP, day=datetime(2026, 1, 15, 9)), RULES, Resolver()), "invalid_time", "time")

    def test_naive_or_malformed_timestamps_fail_and_absent_time_stays_unknown(self):
        for bad in ("2026-07-01T10:00:00", "not-a-time", datetime(2026, 7, 1, 10)):
            with self.subTest(bad=bad):
                self.assert_failed(sanitize(row(at=bad), RULES, Resolver()), "invalid_time", "time")
        rec = sanitize(row(at=DROP), RULES, Resolver()).record
        self.assertEqual((rec.occurred_at, rec.original_date, rec.date_precision), (None, None, "unknown"))

    def test_currency_amounts_need_an_iso_code(self):
        money = {"key": f"{CANARY}-1", "doc": f"{CANARY}-doc", "kind": "MAT", "amt": "12.30"}
        self.assertEqual(sanitize({**money, "cur": "USD"}, MONEY, Resolver()).record.currency, "USD")
        self.assert_failed(sanitize({**money, "cur": "usd"}, MONEY, Resolver()), "invalid_currency", "currency")
        self.assert_failed(sanitize(money, MONEY, Resolver()), "invalid_currency", "currency")

    def test_rules_reject_ambiguous_roles(self):
        base = RULES.model_dump()
        for change in ({"ignored_fields": frozenset({"qty"})}, {"currency_field": "cur"},
                       {"unit": None}, {"date_field": "at"}, {"category_map": {}}):
            with self.subTest(change=sorted(change)), self.assertRaises(ValueError):
                SanitizerRules(**{**base, **change})

    def test_batch_is_all_or_nothing_with_a_canonical_digest(self):
        batch = sanitize_all([row(), row(key=f"{CANARY}-2")], RULES, Resolver())
        self.assertEqual([r.source_id for r in batch.records], [SRC, SRC2])
        self.assertEqual(batch.content_digest, canonical_digest(batch.records))
        changed = sanitize_all([row(qty="7.51"), row(key=f"{CANARY}-2")], RULES, Resolver())
        self.assertNotEqual(changed.content_digest, batch.content_digest)
        for rows, code, index in (([row(), row()], "duplicate_source", 1),
                                  ([row(), row(kind="UNKNOWN")], "missing_mapping", 1)):
            with self.subTest(code=code):
                failed = sanitize_all(rows, RULES, Resolver())
                self.assertEqual((failed.records, failed.content_digest, failed.failed_index, failed.failure.code),
                                 ((), None, index, code))
                self.assertNotIn(CANARY, failed.model_dump_json())


if __name__ == "__main__":
    unittest.main()
