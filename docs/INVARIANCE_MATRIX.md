---
title: Invariance and determinism matrix
version: 0.1.0
status: proposed
tags: [currentcraft, invariance, determinism, tests]
---

# Invariance and determinism matrix

> [!warning] Status: proposed draft
> Drafted from a read of the repository at commit `c830be0`. Nothing here was executed. Review before merging.

Each row is one claim and the test that enforces it. 82 claims were read: 74 unit tested, 3 runtime checked, 5 with no enforcing test. All fixtures are synthetic. The tests were read, not run.

Every row was checked a second time against the test code at `c830be0`: 59 matched as written, 16 were reworded to say only what the named test asserts, and 7 had no enforcing test. The gauge battery rows rest on one test that asserts the battery's overall pass flag and inspects the frame-rotation check; the other transforms are not asserted one by one.

On 2026-12-14, after pull requests 72 and 73 merged, two of those 7 rows were rewritten to say what the two merged test modules assert: the pseudonym salt row and the L-system order row. Both were written from a read of the merged tests. No other row was read again.

## No enforcing test found

Four rows are limits the docs admit. The operand compression row is a boundary with no behaviour test.

| Slice | Claim | Note |
| --- | --- | --- |
| gauge | Distance ties can break differently under permutation. | Explicit documentation limit. |
| gauge | Holonomy loops enclosing more than pi curvature are ambiguous. | Construction limit; no test found. |
| gauge | Director recovery is weak and uniform textures can show spurious defects. | Docs provide rates but no regression test for those rates. |
| geodesic probe | Shortest-path tree breaks equal-length ties by stable node-ID rank. | No equal-length tie test found. |
| operand compression | Numerical compression cannot create domain meaning or authority. | No compression behavior test beyond contract boundary. |

## Tests to add first

1. **Salt and replicate.** Done in pull request 72: `tests/test_salt_replication.py`. It covers the pseudonym salt in ingestion and the tensorizer. Run salts used elsewhere are not covered.
2. **L-system order.** Done in pull request 73: `tests/test_lsys_order.py`. It pins the order dependence. It does not make reordered profiles equal.
3. **Identifier leakage.** Put an identifier only in ID fields, then in title or text. Assert that embeddings change only in the second case. Not started.
4. **Distance ties.** Add an equal-distance fixture for the gauge and geodesic slices. Not started.

## Gauge

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| per-node frame rotation | Only gauge-invariant readings are signal; frame-dependent readings are bookkeeping. | [test_gauge_numpy_adapters.py](../tests/test_gauge_numpy_adapters.py) `Reduction.test_invariance_battery_passes_and_gauge_moves` | runtime-check | invariant_max_dev < 1e-10; gauge change > 0.5 |
| symmetry battery | The service invariance battery passes; frame rotation changes gauge-dependent output while invariant deviation stays below 1e-10. | [test_gauge_numpy_adapters.py](../tests/test_gauge_numpy_adapters.py) `Reduction.test_invariance_battery_passes_and_gauge_moves` | runtime-check | chk.passed; frame_rotation gauge_dependent_max_change > 0.5; invariant_max_dev < 1e-10 |
| node permutation / canonical orientation | Edges are canonicalized so node IDs increase across each edge. | [test_gauge_numpy_adapters.py](../tests/test_gauge_numpy_adapters.py) `Reduction.test_edges_are_canonical` | unit-test | all edge endpoint IDs satisfy ids[a] < ids[b] |
| digest stability | Gauge request digests are stable for identical requests. | [test_gauge_contracts.py](../tests/test_gauge_contracts.py) `Requests.test_valid_request_and_stable_digest` | unit-test | exact |
| gauge transformation | The service invariance battery passes for the checked frame rotation; its invariant deviation is below 1e-10. | [test_gauge_numpy_adapters.py](../tests/test_gauge_numpy_adapters.py) `Reduction.test_invariance_battery_passes_and_gauge_moves` | runtime-check | frame_rotation invariant_max_dev < 1e-10; gauge_dependent_max_change > 0.5 |
| loop winding / there-and-back | Supply-demand synthetic boundary loop winds once and a retraced loop winds zero. | [test_gauge_numpy_adapters.py](../tests/test_gauge_numpy_adapters.py) `SupplyDemandWinding.test_boundary_loop_winds_once` | unit-test | abs winding = 1; retraced = 0 |
| charge quantization | Gauge charges are half-integer quantized for axis directors. | [test_gauge_numpy_adapters.py](../tests/test_gauge_numpy_adapters.py) `Reduction.test_charges_are_quantized` | unit-test | /2q-round(2q)/ <= 1e-12 |
| distance ties under permutation | Distance ties can break differently under permutation. | none found | stated-only | not pinned |
| holonomy wrap | Holonomy loops enclosing more than pi curvature are ambiguous. | none found | stated-only | not pinned |
| director recovery / spurious defects | Director recovery is weak and uniform textures can show spurious defects. | none found | stated-only | not pinned |

## Geodesic probe

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| global rotation; scale x1000; translation; node permutation | Geodesic descriptor and perturbation responses are invariant to rotation, scale, translation and node permutation. | [test_geodesic_probe.py](../tests/test_geodesic_probe.py) `Probe.test_full_probe_symmetries_include_response` | unit-test | allclose atol=1e-9 |
| per-node frame rotation | Gauge transport readout cancels independently rotated local frames. | [test_geodesic_probe.py](../tests/test_geodesic_probe.py) `Transport.test_gauge_cancels_along_paths` | unit-test | allclose atol=1e-12 |
| path tie-breaking | Shortest-path tree breaks equal-length ties by stable node-ID rank. | none found | stated-only | not pinned |
| missingness mask | Missing geodesic balls are masked, not scientific zeros. | [test_geodesic_probe.py](../tests/test_geodesic_probe.py) `Transport.test_missing_is_masked` | unit-test | mask false and output zero placeholder |
| finite perturbation semantics | The probe returns finite, nonnegative response tensors of the expected shape and passes its invariance battery. | [test_geodesic_probe.py](../tests/test_geodesic_probe.py) `Probe.test_shared_store_perturbation_shapes_and_finite_values` | unit-test | response shape (2,2,2,6); tensor values finite; response_rms >= 0; invariant battery passed |

## Simulation/plate

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| time-step refinement / conservation | Velocity-Verlet energy error is second order and spin drift is tiny. | [test_plate.py](../tests/test_plate.py) `Dynamics.test_energy_error_is_second_order_and_spin_conserved` | unit-test | max_e < 1e-5; ratio 3.5<ratio<4.5; max_l<1e-9 |
| reflection / mirror symmetry | Isosceles plate mirror symmetry holds. | [test_plate.py](../tests/test_plate.py) `Dynamics.test_mirror_symmetry_holds` | unit-test | max_mirror < 1e-9; crossing radial offset <1e-9 |
| time reversal | The plate integrator is time reversible. | [test_plate.py](../tests/test_plate.py) `Dynamics.test_time_reversal` | unit-test | position error <1e-8 |
| event continuity / no reset | A mass event at t=10 is applied while times continue increasing to about t=20 and both masses appear. | [test_plate.py](../tests/test_plate.py) `Service.test_mass_event_continues_without_reset` | unit-test | mass event tuple == (10.0,); times strictly increasing; masses include 0.3 and 0.6; final time AlmostEqual(20.0, places=6) |
| whole-arc derivative bound | Arc derivative bound dominates dense samples in both frames. | [test_plate.py](../tests/test_plate.py) `Field.test_arc_bound_dominates_dense_samples` | unit-test | sample max <= bound*(1+1e-12) |
| node permutation | Simulation request/result digest and outputs are invariant to input node order. | [test_node_order.py](../tests/test_node_order.py) `NodeOrder.test_shuffled_nodes_give_the_same_digest_and_results` | unit-test | request digest, events, slices exact; coupling array exact |

## Persistence/messaging

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| replay determinism / idempotent rerun | Identical plate reruns are idempotent in broker output. | [test_plate.py](../tests/test_plate.py) `Service.test_publishes_every_crossing_then_summary` | unit-test | second run log length exactly unchanged |
| digest idempotency | Source-object persistence is idempotent for same digest and versions changes. | [test_persistence.py](../tests/test_persistence.py) `PersistenceContract.test_put_is_idempotent_and_versions_changes` | unit-test | first stored true, duplicate false, version 2 on content change |
| idempotent command replay | Commands run once and return first outcome on replay. | [test_persistence.py](../tests/test_persistence.py) `PersistenceContract.test_run_once_applies_a_command_once` | unit-test | calls=1; original recorded_at retained |
| outbox idempotency | Outbox relay deduplicates events and is transactional. | [test_persistence.py](../tests/test_persistence.py) `PersistenceContract.test_outbox_is_transactional_and_relay_dedups` | unit-test | first relay 2; second 0; log len 2 |
| idempotency / offset replay | In-memory broker drops duplicate event IDs and supports offset replay. | [test_messaging.py](../tests/test_messaging.py) `Broker.test_idempotent_replay_and_offsets` | unit-test | publish duplicate returns False; replay lengths 2, 1, and offset replay length 1 |
| idempotent redelivery | Durable redelivery after lost ack is deduplicated by inbox marker. | [test_durable_messaging.py](../tests/test_durable_messaging.py) `DurableBehavior.test_commit_precedes_ack_and_replay_inbox_deduplicates` | unit-test | handler calls == 1 |
| delivery semantics | The durable in-memory broker deduplicates event IDs while independent consumers receive the event. | [test_durable_messaging.py](../tests/test_durable_messaging.py) `DurableBehavior.test_confirm_dedup_and_independent_consumers` | unit-test | first duplicate False; second duplicate True; ingest empty after ack; index fetch length 1 |
| event digest stability | Republishing an identical event reconstructs the same event ID. | [test_bov_fsv_event_chains.py](../tests/test_bov_fsv_event_chains.py) `EventChainV1.test_republishing_is_idempotent` | unit-test | event IDs exact equal |

## Probe/winding

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| spin-sign invariance | A negative-spin vortex ring certifies index +1, independent of circulation sign. | [test_plate.py](../tests/test_plate.py) `Winding.test_negative_vortex_still_index_plus_one` | unit-test | (status, certified_index) == ('certified', 1) |
| sample density guard | Undersampled rings remain sampled_only, not certified. | [test_plate.py](../tests/test_plate.py) `Winding.test_undersampled_ring_is_sampled_only` | unit-test | status sampled_only; winding_valid false |
| rotation sign | Clockwise and counterclockwise solid rotations both have spatial index +1. | [test_velocity_winding.py](../tests/test_velocity_winding.py) `Winding.test_rotation_both_signs_index_positive` | unit-test | certified index == 1 |
| aliasing / certification | The 64-turn field at 64 samples is sampled_only with index 0; a supplied derivative bound prevents certification. | [test_velocity_winding.py](../tests/test_velocity_winding.py) `Winding.test_aliased_64_turn_field` | unit-test | 64-sample case status sampled_only/index 0; bounded case winding_valid false and minimum clearance < 0 |
| unequal angle spacing | Unequal angular spacing is supported when endpoints are valid. | [test_velocity_winding.py](../tests/test_velocity_winding.py) `Winding.test_unequal_angles_and_endpoint_validation` | unit-test | certified index ==1 |

## Probe

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| analytic field controls | The rotation analytic ring control yields eta=1, zero leakage, circulation approximately 2*pi, and certified index 1. | [test_probe.py](../tests/test_probe.py) `AnalyticControls.test_rotation` | unit-test | eta ~= 1; leak ~= 0 (places=12); circulation ~= 2*pi (places=6); certified_index == 1 |
| boundedness under outward push | Barrier brackets never leave their window under maximal outward pushes. | [test_probe.py](../tests/test_probe.py) `Brackets.test_hard_pushes_never_leave` | unit-test | 10,000 pushes; strict interior; finite barrier |
| phase rotation | Plate phase rotates slab coordinates by negative phase. | [test_probe.py](../tests/test_probe.py) `Geometry.test_phase_rotates_coordinates` | unit-test | allclose atol=1e-12 |
| cluster digest stability | Mutual-kNN candidate cluster IDs are stable on repeat. | [test_probe.py](../tests/test_probe.py) `LensAndCandidates.test_two_groups_two_clusters` | unit-test | cluster_id list identical on repeat |

## Splice

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| chart rotation / reflection | Phase chart rotation and mirroring preserve pairwise coupling. | [test_sparse_phase_splice.py](../tests/test_sparse_phase_splice.py) `PhaseChartControls.test_rotation_by_a_bin_and_mirroring_leave_pairwise_coupling_unchanged` | unit-test | places=12 |
| sparse layout / norm | Splice vectors have unit norm and increasing sparse indices. | [test_sparse_phase_splice.py](../tests/test_sparse_phase_splice.py) `SparseSpace.test_layout_is_zero_based_increasing_unit_norm_and_round_trips_to_sparsevec` | unit-test | norm places=5; indices strict increasing |
| factorization identity | Cosine factorizes exactly into content times phase coupling. | [test_sparse_phase_splice.py](../tests/test_sparse_phase_splice.py) `SparseSpace.test_cosine_factorises_into_content_times_coupling` | unit-test | allclose atol=2e-6 |
| replay determinism | Splice output is deterministic on repeated identical input. | [test_sparse_phase_splice.py](../tests/test_sparse_phase_splice.py) `SparseSpace.test_deterministic` | unit-test | model_dump_json exact equality |
| space identity | Changing chart concentration creates a new model space; repeating the same profile preserves space identity. | [test_sparse_phase_splice.py](../tests/test_sparse_phase_splice.py) `PhaseChartControls.test_any_parameter_change_is_a_new_space` | unit-test | model_version differs for concentration 4.0 vs 4.5; repeated 4.0 profiles have equal spaces |

## Subsystem contracts

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| variable order | Configuration count is invariant to variable order. | [test_subsystem_contracts.py](../tests/test_subsystem_contracts.py) `SubsystemContractChecks.test_c7_order_invariance` | unit-test | count exactly 3952 for 3 shuffles |
| authority separation | Configuration readings are computed evidence, never approvals. | [test_subsystem_contracts.py](../tests/test_subsystem_contracts.py) `SubsystemContractChecks.test_c8_readings_are_not_approvals` | unit-test | epistemic computed; approval None |

## Contract Markov

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| edge order | Contract Markov model digest is invariant to transition-edge order. | [test_contract_markov_paths.py](../tests/test_contract_markov_paths.py) `ContractMarkovTests.test_model_digest_order_invariant` | unit-test | digest exact equality |
| solver determinism | One-step hand-computed absorption probabilities (.75/.25) and expected epochs (1) match the solver. | [test_contract_markov_paths.py](../tests/test_contract_markov_paths.py) `ContractMarkovTests.test_absorption_hand_computed` | unit-test | probabilities and expected epochs assertAlmostEqual to .75, .25, and 1 (default places=7); incomplete false |
| evidence/probability separation | Evidence score does not scale Markov probabilities. | [test_contract_markov_paths.py](../tests/test_contract_markov_paths.py) `ContractMarkovTests.test_evidence_does_not_scale_probability` | unit-test | probabilities equal; evidence score differs |
| finite horizon semantics | Horizon exhaustion is unresolved, not blocked. | [test_contract_markov_paths.py](../tests/test_contract_markov_paths.py) `ContractMarkovTests.test_incomplete_not_blocked` | unit-test | blocked=0; unresolved about 0.9 |

## L-system

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| profile key order | L-system profile digest is invariant to JSON key order and equals the canonical-content SHA-256. | [test_lsys_grammar.py](../tests/test_lsys_grammar.py) `Loader.test_digest_ignores_key_order_but_not_content` | unit-test | profile_digest(shuffled) == source_digest; canonical SHA-256 exact |
| production/count order | L-system growth is deterministic and independent of GrowthCount order. | [test_lsys_grammar.py](../tests/test_lsys_grammar.py) `Growth.test_growth_is_deterministic_and_order_independent` | unit-test | objects exactly equal |
| identity/digest propagation | L-system growth carries the profile digest and marks every node Possible. | [test_lsys_grammar.py](../tests/test_lsys_grammar.py) `Growth.test_every_node_is_possible_and_carries_the_digest` | unit-test | all rung possible; node ID prefix exact |
| resource identity exclusion | Resources are rejected in every grammar position and spelling variant. | [test_lsys_resource_symbols.py](../tests/test_lsys_resource_symbols.py) `ResourceSymbolAcceptance.test_grammar_loader_rejects_resource_symbols` | unit-test | all reject fixtures; regex resource symbol rejected |
| sibling/production order | Listing order is content: reordering productions or siblings changes the profile digest and the derivation id. The grown tree, keyed by growth path, does not depend on production list order. Sibling position is part of the growth path. | [test_lsys_order.py](../tests/test_lsys_order.py) `ProductionListOrder`, `SharedPredecessorOrder`, `SiblingOrder` | unit-test | digests and derivation ids differ; tree and unexpanded rewrites exactly equal under production reorder |

## Ingest/tensorizer

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| same bytes replay | Identical adapter input bytes produce equal object IDs and object digests. | [test_ingest.py](../tests/test_ingest.py) `Adapters.test_same_bytes_same_ids` | unit-test | (object_id, digest) tuples exactly equal |
| salt change | Pseudonym tokens change when pseudonym salt changes. | [test_ingest.py](../tests/test_ingest.py) `Adapters.test_pseudonym_depends_on_salt` | unit-test | tokens not equal; regex res-[0-9a-f]{16} |
| idempotent redelivery | Identical re-ingestion later is a no-op. | [test_ingest.py](../tests/test_ingest.py) `Pipeline.test_reingest_identical_bytes_later_is_noop` | unit-test | ring size remains 1 |
| feature-hash repeatability | Feature hashing is deterministic and normalized. | [test_ingest.py](../tests/test_ingest.py) `Tensorizer.test_hashing_is_deterministic_and_normalised` | unit-test | array_equal; norm allclose 1.0 |
| projection immutability | Frozen projection refits do not alter components and retain digest. | [test_ingest.py](../tests/test_ingest.py) `Projection.test_frozen_projection_is_never_refit` | unit-test | digest exact; components array_equal |
| document/revision identity | Workbook document identity survives a new revision while occurrences change. | [test_xlsx_workbook.py](../tests/test_xlsx_workbook.py) `XlsxWorkbook.test_document_identity_survives_a_new_revision` | unit-test | document ID equal; revision/task IDs differ |
| replay determinism | XLSX re-ingestion is idempotent. | [test_xlsx_workbook.py](../tests/test_xlsx_workbook.py) `XlsxWorkbook.test_reingest_is_idempotent` | unit-test | all IDs/digests exact; ring unchanged |
| cross-version digest stability | Reference bundles are byte-deterministic with a golden digest. | [test_reference_hydration_acceptance.py](../tests/test_reference_hydration_acceptance.py) `ExtractionAcceptance.test_bundle_is_deterministic_and_matches_golden_digest` | unit-test | JSON exact; golden SHA256 exact |
| opaque identity formula | Reference node IDs are derived from handle, source hash, spans and ordinal. | [test_reference_hydration_acceptance.py](../tests/test_reference_hydration_acceptance.py) `ClosedAcceptanceCriteria.test_reference_node_identity_algorithm_is_unchanged` | unit-test | sha prefix exact 32 hex |
| pseudonym salt invariance | Changing the pseudonym salt changes resource tokens and object digests only. Object ids, content, which resources share a token, tensors and the projection digest are unchanged. Replicates of one salt are identical. | [test_salt_replication.py](../tests/test_salt_replication.py) `SaltAndReplicate` | unit-test | exact equality; arrays array_equal |

## HTTP handles

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| projection parity | HTTP document GET matches standalone projection and omits raw identifiers. | [test_http_documents.py](../tests/test_http_documents.py) `ReadRouteTests.test_head_matches_standalone_projection` | unit-test | response JSON equals standalone projection; raw canaries absent |
| idempotent intake retry | HTTP retry of identical upload reuses the same event ID. | [test_http_e2e.py](../tests/test_http_e2e.py) `IntegratedApiAcceptance.test_http_upload_worker_status_reads_revisions_and_retry` | unit-test | duplicate true; event_id exact |

## Evaluation harness

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| judgment/run order | Evaluation reports are invariant to input order. | [test_evaluation_harness.py](../tests/test_evaluation_harness.py) `Report.test_full_report_is_deterministic` | unit-test | reports exactly equal |
| scenario/policy order | Agentic utility assessment digest and scores are invariant to scenario/policy order. | [test_agentic_utility_invariants.py](../tests/test_agentic_utility_invariants.py) `ScoreAndReceiptInvariants.test_assessment_digest_ignores_input_order` | unit-test | digest/scores exact |
| deadline scheduling order | Shared deadline evaluation allocates budget deterministically by canonical policy ID. | [test_agentic_utility_deadline_order.py](../tests/test_agentic_utility_deadline_order.py) `DeadlineOrderTests.test_policy_order_does_not_change_budget_allocation` | unit-test | digest/scores exact; one completion |
| empty metric semantics | Evaluation metric with no judged population is omitted, not zero. | [test_evaluation_harness.py](../tests/test_evaluation_harness.py) `Retrieval.test_no_judgments_omits_metric` | unit-test | empty map / None exact |

## Feature graph

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| feature/selection order | Feature graph canonical ordering preserves graph and request digests. | [test_feature_graph.py](../tests/test_feature_graph.py) `FeatureGraphTests.test_canonical_order_preserves_digest_and_ids` | unit-test | digest exact; IDs sorted |
| snapshot replay/CAS | Feature graph identical append is idempotent and CAS protects revisions. | [test_feature_graph.py](../tests/test_feature_graph.py) `FeatureGraphTests.test_append_is_idempotent_and_cas_protected` | unit-test | history length 1; stale writes reject |
| index parity / exact revision | Feature graph query index matches standalone evaluation without history scan. | [test_feature_graph_query_index.py](../tests/test_feature_graph_query_index.py) `FeatureGraphQueryIndexTests.test_indexed_service_matches_standalone_evaluation_without_history_scan` | unit-test | result equality; history patched to fail |

## HFGT

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| incidence identity | HFGT incidence product equals five-rule construction on random systems. | [test_hfgt.py](../tests/test_hfgt.py) `Identities.test_incidence_product_equals_five_rules_on_random_systems` | unit-test | 40 random trials; array_equal |
| constraint mode | HFGT mask and drop modes preserve DOF, readiness and dead ends. | [test_hfgt.py](../tests/test_hfgt.py) `Identities.test_mask_and_drop_agree` | unit-test | exact equality |
| epistemic status | HFGT simulated executions never create capabilities. | [test_hfgt.py](../tests/test_hfgt.py) `Rules.test_simulated_work_never_creates_a_capability` | unit-test | capability absent; gap reported |

## Operand compression

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| opaque-handle identity | OperandProfile JSON round-trip preserves the profile and opaque operand identity. | [test_operand_compression.py](../tests/test_operand_compression.py) `SixDomainReferenceTests.test_round_trip_preserves_existing_ids` | unit-test | restored profile equals original; operand object_id equals UUID(int=3) |
| compression boundary | Numerical compression cannot create domain meaning or authority. | none found | stated-only | not implemented as numerical transform here |

## Embedding enrichment

| Property | Claim | Enforced by | How | Tolerance |
| --- | --- | --- | --- | --- |
| arm/pass alignment | Four enrichment arms close the same number of passes in lockstep. | [test_enrichment.py](../tests/test_enrichment.py) `Rules.test_lockstep_passes` | unit-test | same pass count/index tuples; passes >20 |
| axis shuffle marginal invariance | Axis-shuffle null preserves each coordinate marginal exactly. | [test_enrichment.py](../tests/test_enrichment.py) `Nulls.test_axis_shuffle_preserves_marginals` | unit-test | sorted arrays array_equal |
| height-preserving permutation | Height-preserving null keeps every record height exactly. | [test_enrichment.py](../tests/test_enrichment.py) `Nulls.test_height_preserving_keeps_every_height` | unit-test | allclose atol=1e-12 |
| replay determinism | Identical enrichment requests reproduce digest, sparse hash and shortcuts. | [test_enrichment.py](../tests/test_enrichment.py) `Provenance.test_deterministic` | unit-test | request/sparse SHA/shortcuts exact |

## Skips

`scripts/ci_public.sh` fails when the required API and L-system test modules skip. General test discovery does not reject skips, so tests gated on optional packages or live services can pass by skipping.

## Not claimed

- A passing invariance test shows a reading does not depend on bookkeeping. It does not show the reading means anything about a project.
- No row here was validated on real records.
