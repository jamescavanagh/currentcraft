---
title: Bounded synthetic utility runtime
version: 0.1.2
status: implementation candidate; live transactional staging deferred
---
# PR 2: NumPy solver, bounded utility, escalation proposals

Depends on PR 1's contract-markov/v1 boundary, not on the sparse-graph package.
NumPy is infrastructure only. Solve for B and t without explicitly inverting a matrix.
Validate finite stochastic rows, reject rho(Q)>=1 within declared tolerance, check
residual and condition number. Finite-horizon unresolved mass is never redistributed.
A direct NumPy/LAPACK solve cannot be cooperatively interrupted inside the call; check
elapsed time after return and reject late results. A wall budget is NOT hard real-time.

Utility is declared expected money in one currency per clause, with explicit epoch cost
schedule and gamma. net = success_value * finite_horizon_fulfilled - discounted_costs
- estimated_cost_delta - discounted expected model-blocked damages. Damages accrue on
cumulative modeled blocked occupancy at each epoch, only when explicitly enabled by
this synthetic scenario. This is not a legal interpretation or inferred actual cost.
No mixing probability and money without the declared success_value monetary scale.

Allocated budget is not remaining budget. Enforce committed_cost + positive incremental
cost <= allocated_budget. Negative incremental cost requires no new allocation but does
not remove any other prerequisite. Verification requires explicit evidence references
AND verified=True. AND prerequisites are checked separately from probabilities.
Policies carry their own explicit revised chain; proposed edge IDs alone are not a model.
Reject mismatched clause, currency, model revision or state set. Guardrail rejection
never creates authority. Rank only complete, guardrail-passing candidates; retained
incomplete/rejected entries keep reasons and are never relabeled as zero probability.

Bounds: max candidate count, total elapsed wall budget, per-model dimensions and finite
horizon. Shared budget across all clauses/policies. Receipts record attempted/completed
counts, actual measured duration and termination. Never truncate candidates silently.

No automatic persistence. If all candidates fail or a run is incomplete, return an
escalation recommendation only. Durable staging is a separate explicit HIL command.
This slice supplies a validation contract/port for that future command, not a fabricated
Postgres hold store. Existing UoW/outbox integration requires a documented target record,
version semantics, authority verifier, idempotency and actual transaction tests before
activation. Source aggregate versions are untouched by evaluation.

No Monte Carlo sampler is added: deterministic finite-horizon matrix rollout is the
bounded baseline. Sampled/LLM paths cannot emit authority. Whole-arc winding certification
is a different instrument and is not manufactured as a Markov solver receipt.

## Revision 2: boundary and artifact hardening

Application entry revalidates budget, scenarios and policies instead of trusting
model_copy/model_construct. Revalidation time is included in measured elapsed time.
At most 32 clauses are accepted. Every candidate checks the shared deadline before
guardrail work. Receipt invariants cross-check returned projections, completion counts,
probabilities, costs, ranking and incomplete outcomes. Unsolved candidates cannot
assert probabilities or ranked utility.

A generic infrastructure PinnedSnapshotProvider verifies immutable artifact bytes
against a separately supplied SHA-256 before decoding. Defaults: 128 artifacts, 1 MiB
per artifact, 16 MiB combined; excess is rejected without truncation. Duplicate IDs
are rejected even for identical content; revisions cannot silently shadow one another.
Every read returns a freshly decoded value. The trusted deterministic decoder is injected
by the composition root; the provider does not depend on the later dashboard model.

Artifact identity is NOT source correctness: source_digest remains a separately declared
upstream provenance value. Hash agreement proves only the supplied bytes match the pin.
No file/network/database access, events, migration or baseline generation occurs in
this provider. Its in-memory asset storage is not durable persistence.

The existing event envelope has no simulation review-request kind. Existing gate.decision
and hil.label kinds must not be repurposed. Durable staging stays disabled pending an
explicit event-type decision, target review record, source-version locking contract,
real authority verifier and transaction tests. No existing event IDs were changed.

## Revision 3: deterministic order under a shared deadline

Candidates are evaluated in canonical `policy_id` order, the same order the assessment
digest hashes. Before this, two calls with the same digest could rank different
candidates when the shared wall budget ran out part-way, because evaluation followed
the caller's order. Reordering scenarios or policies now changes neither the digest
nor the scores. The budget is still cooperative, not hard real-time.

