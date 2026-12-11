# simulation_http contracts (generated)

Generated from source. Synthetic assessment only; never execution authority.

## ContractSnapshot

| Field | Required | Meaning |
| --- | --- | --- |
| `contract_id` | True | Opaque public contract handle supplied by a synthetic snapshot provider. |
| `revision` | True | Exact opaque snapshot revision. |
| `source_digest` | True | Digest-pinned synthetic source snapshot. |
| `scenarios` | True | Active synthetic clause models and explicit prerequisite sets. |
| `basis` | False | Only synthetic snapshots are accepted in this slice. |

[Schema](ContractSnapshot.schema.json)

## DashboardAssessment

| Field | Required | Meaning |
| --- | --- | --- |
| `contract_id` | True | Opaque contract handle. |
| `snapshot_revision` | True | Exact server snapshot revision evaluated. |
| `source_digest` | True | Digest of the source snapshot, not a generated model confidence. |
| `receipt` | True | All candidate outcomes, budgets and explicit no-authority flags. |

[Schema](DashboardAssessment.schema.json)

## FulfillmentSummary

| Field | Required | Meaning |
| --- | --- | --- |
| `contract_id` | True | Opaque contract handle. |
| `snapshot_revision` | True | Exact synthetic baseline revision. |
| `source_digest` | True | Digest-pinned baseline snapshot. |
| `projections` | True | Modeled baseline readings, not actual contract status. |

[Schema](FulfillmentSummary.schema.json)

## ContractPathsRequest

| Field | Required | Meaning |
| --- | --- | --- |
| `contract_id` | True | Opaque synthetic contract handle, not a source-system business number. |
| `clause_ids` | True | Explicit active clause handles within the selected snapshot. |
| `candidate_policies` | False | Counterfactual synthetic policies; never executable commands. |
| `budget` | False | Shared bounded compute policy for this what-if run. |

[Schema](ContractPathsRequest.schema.json)
