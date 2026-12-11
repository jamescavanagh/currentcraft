# PublicSourceSanitizer

Status: **public generic implementation with synthetic conformance tests**. It implements the raw-to-public field selection responsibility in [SOURCE_ADAPTER_BOUNDARY.md](SOURCE_ADAPTER_BOUNDARY.md). It does not implement a source adapter, a source port, private mappings, a source-version envelope, or live wiring.

## Composition

Private source adapter -> raw row mappings -> `sanitize_all(rows, rules, resolver)` -> `PublicSourceRecord` tuple and canonical digest -> public use cases.

- `SanitizerRules` is versioned private configuration. It names the raw source key, evidence key, category, optional project key, amount, currency, timestamp and date fields; maps raw category codes to public categories; and lists raw fields that are deliberately dropped. Every raw field has exactly one role. Category codes and ignored field names are excluded from `repr`; mapped raw field names are not, so treat the rules object itself as private. Build rules in private composition and do not log them.
- `OpaqueIdResolver` is a private crosswalk from raw keys to stable opaque UUIDs per namespace (`source`, `evidence`, `project`). Returning `None` means no approved mapping. Public code never hashes or displays raw keys.

## Behavior

- **Allowlist only.** Any raw field not mapped or explicitly ignored rejects the row. Ignored fields never reach the record.
- **Exact values.** Amounts accept `Decimal`, `int`, or plain decimal strings; floats, booleans, exponents, NaN and infinity fail. Currency amounts need a three-letter uppercase code. This is a format check only: codes are not validated against the ISO 4217 list, so private rules must map only approved currencies. A unit is emitted only with an amount.
- **Time semantics.** Aware timestamps stay as observed. A known date without time keeps `original_date` and gets 9:00 America/Los_Angeles with that date's offset. Absence stays `unknown`. Naive timestamps fail.
- **Safe failures.** Failures carry a controlled code, a public role and the rules version, never raw values, raw field names, upstream exception text or `ValidationError` dumps.
- **All or nothing.** A batch fails on the first bad row with its index and publishes no records. A public source identity appears at most once per extraction. `content_digest` is SHA-256 over the ordered public payload and can fill `ExtractionManifest.content_digest`.

This is not a secret detector. A private rule that maps a sensitive field into an allowlisted role passes it through; rule review is the control. Missing private configuration must fail closed in composition; synthetic rules never stand in for approved mappings.

## Not covered

Source-version provenance, opaque snapshot-token handles, manifest limitation codes, egress sentinels for other surfaces, the destination port and its reconciliation semantics remain as specified in the boundary document.

Run: `python -m unittest tests.test_public_source_sanitizer tests.test_public_source_sanitizer_boundaries -v`.
