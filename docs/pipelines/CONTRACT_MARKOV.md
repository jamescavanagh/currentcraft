---
title: Synthetic contract-path evaluation
version: 0.1.0
status: implementation candidate; not release accepted
---
# PR 1: domain contracts and reference Markov engine

Evaluation is a synthetic what-if, not actual contract fulfillment, breach proof or
work release. Base: Currentcraft 4904bedc2d0554380bb49610790f4894855055a0.
Domain uses frozen stdlib dataclasses only. Application models use `_Frozen`, with
descriptions on every field. Arrays, solvers and HTTP frameworks never enter domain
or application. PR 2 and PR 3 consume the exact versioned application interface.

## Semantics

- Typed requirement graph has explicit REQUIRES, SUPPLIED_BY, ALLOCATED_TO,
  PREDECESSOR_OF and SUBSTITUTES_FOR links. Every mandatory requirement must be
  explicitly FULFILLED. One path or an alternative supplier does not fulfill an AND set.
- The typed graph is not automatically converted into a Markov chain. A separately
  declared synthetic transition model defines state, epoch and probabilities. A future
  calibrated mapping needs its own evidence and review.
- Edge evidence remains a separate minimum readout. Never multiply a transition
  probability by evidence. No path evidence means Unknown (None), not 0 or 1.
- BLOCKED is a model-defined terminal outcome for THIS scenario, not a legal breach
  determination and not a claim no real recovery path exists. A recoverable operational
  blockage belongs in a transient state.
- Every transient row sums to one within absolute 1e-9, probabilities are finite in
  [0,1], and duplicate edge identities/unmapped endpoints are rejected.
- Exact eventual absorption uses a pure-Python pivoted solve of (I-Q)B=R and
  (I-Q)t=1. Nonabsorbing recurrent classes and singular/ill-conditioned models raise
  typed errors; no silent NaN, default success or forced failure.
- Separately compute finite-horizon fulfilled, blocked and unresolved mass. These sum
  to one. Horizon exhaustion is incomplete, not blocked. The eventual and finite-horizon
  readings have distinct field names. Expected eventual epochs is not horizon-capped.
- Structural reachability and declared stochastic outcome remain different readings.

## Bounds, provenance and safety

Maximum 64 transient states, 4096 transitions, 120 epochs. Synthetic basis, exact model
revision/digest, method and numerical tolerances travel with results. Solver run receipts
contain consumed horizon and reported work, not unmeasured wall-clock claims. Reference
solver checks cooperative deadlines between elimination/rollout steps, not hard preemption.
Every result fixes authorizes_execution=False and requires_hil_release=True.

## Done-when

Deterministic hand-worked absorption and expected time; finite unresolved mass; self-loop
and closed-class rejection; evidence/probability separation; explicit AND requirements;
order invariance; typed invalid numeric errors; generated schema freshness; AST boundaries.

No actual commercial records, calibration, model training, persistence, authority, ERP
write, source graph mutation, endpoint or release-version bump is introduced.
