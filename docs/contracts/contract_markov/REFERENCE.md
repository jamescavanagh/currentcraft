# contract_markov contracts (generated)

Generated from source. Synthetic assessment only; never execution authority.

## CommercialContractClause

Pure frozen domain dataclass. Semantics are defined in the design page.

[Schema](CommercialContractClause.schema.json)

## RequirementNode

Pure frozen domain dataclass. Semantics are defined in the design page.

[Schema](RequirementNode.schema.json)

## RequirementLink

Pure frozen domain dataclass. Semantics are defined in the design page.

[Schema](RequirementLink.schema.json)

## RequirementGraph

Pure frozen domain dataclass. Semantics are defined in the design page.

[Schema](RequirementGraph.schema.json)

## MarkovChain

Pure frozen domain dataclass. Semantics are defined in the design page.

[Schema](MarkovChain.schema.json)

## MarkovTransitionEdge

Pure frozen domain dataclass. Semantics are defined in the design page.

[Schema](MarkovTransitionEdge.schema.json)

## PathFulfillmentProjection

| Field | Required | Meaning |
| --- | --- | --- |
| `schema_version` | False | Versioned evaluation boundary shared by all three PRs. |
| `clause_id` | True | Opaque clause identity, not a legal certification. |
| `model_digest` | True | Digest of the exact declared transition model and revision. |
| `model_id` | True | Opaque synthetic model identity. |
| `model_revision` | True | Exact modeled revision. |
| `modeled_state_ids` | True | Canonical transient state vocabulary, not an asserted realized execution path. |
| `evidence_floor_edge_ids` | False | All known minimum-evidence edges; not proof of a critical path or process bottleneck. |
| `min_evidence_score` | False | Model-wide minimum edge evidence, not transition probability or enumerated path score; None means unknown. |
| `prob_contract_fulfilled` | True | Eventual modeled fulfilled absorption probability, not observed actual fulfillment. |
| `prob_contract_blocked` | True | Eventual terminal blocked probability for this model, not legal breach or exhaustive search proof. |
| `expected_epochs_to_absorption` | True | Expected eventual absorption time from the declared start state. |
| `horizon_fulfilled` | True | Mass absorbed into fulfilled by the finite requested horizon. |
| `horizon_blocked` | True | Mass absorbed into blocked by the finite requested horizon. |
| `unresolved_probability_mass` | True | Mass remaining transient at the finite horizon; never reassigned to blocked. |
| `blocked_occupancy_by_epoch` | True | Cumulative blocked mass after each epoch for explicit synthetic damage accounting. |
| `horizon_epochs` | True | Actual finite rollout horizon; no silent truncation. |
| `is_incomplete_search` | True | True when finite horizon leaves unresolved mass above the declared threshold. |
| `method` | True | Executed numerical method, not an inferred runtime claim. |
| `residual` | True | Measured maximum linear-system residual. |
| `tolerance` | False | Absolute stochastic and residual tolerance. |
| `authorizes_execution` | False | Simulation never authorizes execution. |
| `requires_hil_release` | False | Consequences require separate accountable human release. |

[Schema](PathFulfillmentProjection.schema.json)
