# agentic_utility contracts (generated)

Generated from source. Synthetic assessment only; never execution authority.

## SimulationBudget

| Field | Required | Meaning |
| --- | --- | --- |
| `max_horizon_epochs` | False | Finite horizon, not eventual absorption time. |
| `max_candidate_branches` | False | Hard total candidate limit; never silently truncate. |
| `max_wall_clock_ms` | False | Cooperative whole-run wall budget; NumPy calls are not hard preemptible. |
| `discount_factor_gamma` | False | Unitless Decimal discount factor per declared synthetic epoch. |

[Schema](SimulationBudget.schema.json)

## ClauseScenario

| Field | Required | Meaning |
| --- | --- | --- |
| `clause` | True | Synthetic monetary target; never legal fulfillment or execution authority. |
| `requirements` | True | Explicit mandatory prerequisite AND basis, separate from the target deliverable; no averaging of prerequisites. |
| `baseline` | True | Declared synthetic kernel, not inferred from evidence scores or sparse adjacency. |
| `committed_cost` | False | Already committed money in the clause currency. |
| `success_value` | True | Explicit monetary scale for scenario success utility. |
| `damages_enabled` | False | Explicit hypothetical blocked-occupancy penalty; not a legal entitlement. |

[Schema](ClauseScenario.schema.json)

## CandidateActionPolicy

| Field | Required | Meaning |
| --- | --- | --- |
| `policy_id` | True | Opaque candidate identity. |
| `clause_id` | True | Opaque target clause identity. |
| `baseline_revision` | True | Exact baseline model revision being compared. |
| `action_type` | True | Hypothetical action kind, never an executable command. |
| `estimated_cost_delta` | True | Incremental money at epoch zero, in the stated currency. |
| `currency` | True | Explicit cost currency; must equal clause currency. |
| `proposed_edges` | False | Opaque proposed source edge identities; not themselves a transition kernel. |
| `has_verified_evidence` | True | Synthetic verification assertion; real verifier integration is not implemented. |
| `evidence_refs` | False | Opaque evidence sidecars required in addition to the verification assertion. |
| `chain` | True | Explicit counterfactual kernel; same modeled state semantics as baseline. |
| `epoch_costs` | True | Nonnegative expected regulatory money costs at epochs 0 through horizon-1. |

[Schema](CandidateActionPolicy.schema.json)

## AgenticUtilityScore

| Field | Required | Meaning |
| --- | --- | --- |
| `policy_id` | True | Opaque policy identity. |
| `clause_id` | True | Opaque clause identity. |
| `expected_regulatory_cost` | False | Discounted expected epoch money, never mixed directly with probability. |
| `expected_liquidated_damages` | False | Explicit scenario penalty from discounted cumulative terminal-blocked occupancy. |
| `contract_fulfillment_prob` | False | Finite-horizon modeled fulfilled probability; None means not evaluated. |
| `net_agentic_utility` | False | Monetary success value minus costs and declared penalties; None means not ranked. |
| `guardrail_passed` | True | Prerequisites and input policies passed; not execution authority. |
| `rejection_reason` | False | Sanitized rejection/incompletion code; no raw exception text. |
| `projection` | False | Full modeled probability/provenance reading, when solved. |
| `authorizes_execution` | False | A utility score cannot authorize an action. |
| `requires_hil_release` | False | Separate human release is always required. |

[Schema](AgenticUtilityScore.schema.json)

## UtilityReceipt

| Field | Required | Meaning |
| --- | --- | --- |
| `assessment_digest` | True | Canonical complete scenario/policy/budget digest; measured elapsed time is excluded. |
| `scores` | True | Every input policy, including incomplete/rejected candidates. |
| `ranked_policy_ids` | True | Complete passing policies only, sorted by descending monetary utility then opaque ID. |
| `hold_recommended` | True | Advisory escalation/hold recommendation only; no ledger mutation. |
| `incomplete` | True | Any horizon or compute incompletion, distinct from terminal blocked outcomes. |
| `attempted` | True | Count for which solver execution was attempted. |
| `completed` | True | Count of solver results returned within the whole-run budget. |
| `elapsed_ms` | True | Measured whole-run evaluation duration, not a hard preemption guarantee. |
| `persist_escalation` | False | Evaluation does not persist a hold, outbox message or source mutation. |
| `requires_hil_release` | False | Human authority remains separate. |

[Schema](UtilityReceipt.schema.json)

## EscalationProposal

| Field | Required | Meaning |
| --- | --- | --- |
| `proposal_id` | True | Opaque deterministic proposal/idempotency reference. |
| `source_snapshot_digest` | True | Source snapshot whose recommendation may be reviewed. |
| `expected_source_version` | True | Version that a future transactional staging adapter must compare. |
| `reason` | True | Why human review is requested, not an actual hold or release event. |
| `authorizes_execution` | False | A proposal does not create a hold or execution authority. |

[Schema](EscalationProposal.schema.json)
