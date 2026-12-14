---
title: Claims and limits
version: 0.1.0
status: proposed
tags: [currentcraft, claims, limits, evidence]
---

# Claims and limits

> [!warning] Status: proposed draft
> Drafted from a read of the repository at commit `c830be0`. Nothing here was executed. Review before merging.
> The salt and L-system order lines were updated on 2026-12-14, after pull requests 72 and 73 merged, from a read of the two merged test modules.

One page for what Currentcraft does and does not claim. Every analytical page should link here.

## Evidence levels

| Level | Means | Example |
| --- | --- | --- |
| stated | Written on a design page; no enforcing test found | geodesic tie-break by node ID |
| unit tested | A test on a synthetic fixture enforces it | plate mirror symmetry |
| runtime checked | The service refuses to return a result that fails | gauge invariance battery |
| live gated | Tested only when a live service is configured | PostgreSQL 18, JetStream |
| validated on records | Checked against real project records with a held-out set | none yet |

## What is claimed

- Layer boundaries are enforced by AST import tests. See [Docs first](DOCS_FIRST.md).
- Generated reference pages match their contracts; CI fails on drift.
- Persistence is append-only and versioned; delivery through the outbox and JetStream is at least once. See [JetStream](architecture/JETSTREAM.md).
- Gauge readings are returned only after the invariance battery passes. See [Invariance matrix](INVARIANCE_MATRIX.md).
- L-system growth is deterministic for a given profile digest, counts and depth, and stops at Possible. Listing order is part of the profile digest.
- In ingestion and the tensorizer, changing the pseudonym salt changes resource tokens and object digests only. Object ids, content, tensors and the projection digest do not change. Unit tested on synthetic input. See [Invariance matrix](INVARIANCE_MATRIX.md).

## What is not claimed

| Not claimed | Why | Page |
| --- | --- | --- |
| A 1.0.0 release or production readiness | Package is 0.10.0 alpha; the governance blocker is open | [Release record](releases/0.10.0.md) |
| End-to-end exactly-once delivery | No transaction spans PostgreSQL and the broker | [JetStream](architecture/JETSTREAM.md) |
| Verified authority | A shared bearer token proves possession, not identity; the ladder does not check who holds an authority reference | [Release ladder](domain/RELEASE_LADDER.md) |
| A trained CNN or GNN | Stages 5 and 6 are ports only | [CNN to GNN pipeline](pipelines/CNN_GNN_PIPELINE.md) |
| Process meaning for plates, gauges or probes | All results are `embedding_geometry` | [Gauge pipeline](pipelines/GAUGE_PIPELINE.md) |
| An operational forecast | No forecasting code exists; the `supply_demand` director is proposed and untested on bench data | [Gauge pipeline](pipelines/GAUGE_PIPELINE.md) |
| Contract fulfilment or breach | The Markov model is a declared synthetic what-if | [Contract Markov](pipelines/CONTRACT_MARKOV.md) |
| Invariance to salts other than the pseudonym salt | The salt test covers ingestion and the tensorizer only; run salts used elsewhere, such as the enrichment nulls, are not covered | [Invariance matrix](INVARIANCE_MATRIX.md) |
| That a reordered L-system profile is the same profile | Reordering productions or siblings changes the profile digest and the derivation id | [Invariance matrix](INVARIANCE_MATRIX.md) |
| Benchmark results | Metrics exist; the benchmark runner and labelled set do not | [Evaluation](architecture/EVALUATION.md) |
| Secret detection | The public source sanitizer is not a secret detector | [Public source sanitizer](architecture/PUBLIC_SOURCE_SANITIZER.md) |

## Standing rules

- Grammar proposes, evidence disposes, gates decide.
- Readiness is never release. Entering a gate is not approval.
- Simulated or model output never releases work.
- A candidate stays a candidate until a human labels it.
- Retraining a model creates a new model version. Compare labels across versions by agreement, not identity.
- A stable identifier joins runs. It is not a model input.

## Not claimed

- This page is a summary. The linked page is the source for each line.
