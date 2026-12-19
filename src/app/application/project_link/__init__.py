"""Project link: one project, its external key, the work items bound to it, and read-only reconciliation.

Design source: docs/architecture/PROJECT_LINK.md. Contracts and pure rules only; no files, drivers or arrays here.
"""

from .contracts import (CONFIDENCE_LEVEL_MEANINGS, CONTRACTS, FINDING_KIND_MEANINGS, SCHEMA_VERSION,  # noqa: F401
                        BindingDecision, ComparisonMap, ComparisonPair, CompletionEntry, CompletionMap,
                        CompletionMapReview, CompletionReading, DelegatedList, Delegate, DriftFinding, DriftReport,
                        Freshness, MemberBinding, ObservedValue, ProjectLink, SourceObservation)
from .rules import (DATE_SLACK_DAYS, REFUSALS, TOLERANCE, Refused, accept_observation,  # noqa: F401
                    apply_delegated_list, arc_turns, compare_completion, compare_dates, decide, is_stale, propose,
                    read_completion, reconcile, registry_violations, require_digest)

TENSOR_CONTRACTS = ()
