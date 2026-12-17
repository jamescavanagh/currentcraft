---
title: Design intent for pruning, forecasting, identity and retraining
version: 0.1.0
status: proposed
tags: [currentcraft, design-intent, research]
---

# Design intent: pruning, forecasting, identity and retraining

> [!warning] Status: proposed draft
> Drafted from a read of the repository at commit `c830be0`. Nothing here was executed. Review before merging.

Four coordinator intents, recorded as intents. None is implemented. Each lists the condition under which it can be claimed and what must be recorded.

## 1. Prune exploration that is already decided

**Intent.** Do not spend compute on branches whose outcome is frequently decided.

**Condition.** Pruning is safe only with a valid bound, as in alpha-beta or branch and bound. Pruning by frequency, confidence, beam width, sampling or a learned prior is heuristic: it saves compute and may change the answer.

**Record.** The rule, the bound or threshold, the seed, the tie-break, and every pruned branch as not expanded with a reason. A pruned branch is not a decided branch.

**Rule.** Define pruning on invariant quantities and stable identifiers, never on row order.

## 2. Compute the plate, then balance supply and demand elsewhere

**Intent.** Use regression and time series, outside the plate, to balance goods and services.

**Condition.** Regressing quantity on price does not identify a demand curve. The sound first step is demand forecasting with naive and seasonal-naive baselines, evaluated by rolling-origin backtests, feeding an explicit inventory and capacity plan.

**Plate role.** A plate reading may be a candidate feature only. It must be fitted without future data and must beat the same forecast without it. It carries no causal or economic meaning.

## 3. Asset tags as lifecycle key and replication join key

**Intent.** A short tag identifies each asset instance, shows its lifecycle, and joins replicate runs.

**Condition.** The tag is an [external reference](GLOSSARY.md). The lifecycle is the recorded process executions on that identity, not the tag itself. Tag values are private and never appear in the public tree.

**Capacity.** As a worked example, five Base32 characters give 33,554,432 values. If codes are issued at random, a collision becomes about 50% likely near 6,800 issued codes. Issue from a registry and check uniqueness; a check symbol catches typing errors, not duplicates.

**Rule.** The tag joins runs. It is never a model input. Measure replication with label alignment and stability metrics such as the adjusted Rand index.

## 4. Retrain at each phase post-mortem

**Intent.** Retrain the model at the end of each lifecycle phase and record it in lineage.

**Condition.** A retrain is a new model version. Record model, data, code and seed digests. Compare labels before and after by agreement and churn on a fixed replay set.

## Not claimed

- None of these is implemented.
- No trained encoder, forecast, pruning rule or tag registry exists in this repository.
