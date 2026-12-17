---
title: Status of every design page
version: 0.1.0
status: proposed
tags: [currentcraft, status, index]
---

# Status of every design page

> [!warning] Status: proposed draft
> Drafted from a read of the repository at commit `c830be0`. Nothing here was executed. Review before merging.
> Three rows for pages merged in pull request 74 were added on 2026-12-14. No other page was read again.

Package version: **0.10.0, alpha release candidate, not released.** This page is version 1 of the documentation set. It is not a 1.0.0 release claim.

Each page keeps its own status line as the source. This page maps those free-text lines onto six words so a reader can compare pages.

## The six status words

The coordinator accepted these six words on 2026-12-11. That accepts the vocabulary. It does not accept any page, or the word this page assigns to it.

| Word | Means |
| --- | --- |
| `implemented` | Code and tests exist on the default branch for the whole page scope. |
| `partial` | Part of the page scope is implemented; the page names what is not. |
| `candidate` | Implemented for review; not release accepted. |
| `proposed` | Design or requirement only; no implementation is claimed. |
| `research` | Exploratory instrument; results are `embedding_geometry`, never an operational reading. |
| `blocked` | Waiting on a named gate. |

## Pages

| Status | Page | Status line on the page |
| --- | --- | --- |
| `implemented` | [PROCESS_FIRST](domain/PROCESS_FIRST.md) | implemented |
| `implemented` | [INGESTION](architecture/INGESTION.md) | implemented |
| `implemented` | [EMBEDDING_ENRICHMENT](pipelines/EMBEDDING_ENRICHMENT.md) | implemented |
| `implemented` | [PLATE_ISOSCELES](pipelines/PLATE_ISOSCELES.md) | implemented |
| `implemented` | [SPARSE_PHASE_SPLICE](pipelines/SPARSE_PHASE_SPLICE.md) | implemented |
| `implemented` | [XLSX_WORKBOOK](pipelines/XLSX_WORKBOOK.md) | implemented |
| `implemented` | [PUBLIC_SOURCE_SANITIZER](architecture/PUBLIC_SOURCE_SANITIZER.md) | public generic implementation with synthetic conformance tests |
| `partial` | [LSYS_DOMAIN_VOCABULARY](domain/LSYS_DOMAIN_VOCABULARY.md) | implemented (loader and bounded growth); every production a candidate |
| `partial` | [NEEDS_AND_SCOPE](domain/NEEDS_AND_SCOPE.md) | implemented (capture proposal) |
| `partial` | [PROBE](pipelines/PROBE.md) | implemented (backend only) |
| `partial` | [CNN_GNN_PIPELINE](pipelines/CNN_GNN_PIPELINE.md) | stages 1 to 4 are implemented; stages 5 and 6 are ports only |
| `partial` | [HFGT_CAPABILITY_GRAPH](pipelines/HFGT_CAPABILITY_GRAPH.md) | implemented 0.9.9 (translation, kernel, sample, tests); encoder and open decisions deferred to 0.10.0 |
| `partial` | [API_PREREQUISITES](architecture/API_PREREQUISITES.md) | implemented prerequisite slice; HTTP document routes remain pending |
| `partial` | [HTTP_API](architecture/HTTP_API.md) | shell implemented; nonroot Compose API and secret provisioner; live acceptance pending |
| `partial` | [HTTP_DOCUMENTS](architecture/HTTP_DOCUMENTS.md) | read and intake routes implemented; live acceptance pending |
| `partial` | [HTTP_IDENTITY](architecture/HTTP_IDENTITY.md) | decision recorded; helpers added; endpoint integration pending |
| `partial` | [JETSTREAM](architecture/JETSTREAM.md) | implemented; live-server test gated, not executed in the sandbox |
| `partial` | [PERSISTENCE](architecture/PERSISTENCE.md) | repository ports + PostgreSQL 18 SQL adapter + in-memory adapter; DuckDB test stand-in |
| `partial` | [EVALUATION](architecture/EVALUATION.md) | contracts and metrics implemented; private labeled set and benchmark runner not implemented |
| `partial` | [EVIDENCE_CHUNKS](architecture/EVIDENCE_CHUNKS.md) | contracts implemented; extraction and persistence not implemented |
| `partial` | [RELEASE_LADDER](domain/RELEASE_LADDER.md) | contracts and transition table implemented; authority verification, persistence and policy not implemented |
| `candidate` | [CONTRACT_MARKOV](pipelines/CONTRACT_MARKOV.md) | implementation candidate; not release accepted |
| `candidate` | [AGENTIC_UTILITY](pipelines/AGENTIC_UTILITY.md) | implementation candidate; live transactional staging deferred |
| `candidate` | [GRAPH_SOURCE_CHECK](architecture/GRAPH_SOURCE_CHECK.md) | implementation candidate; private graph acceptance not run |
| `candidate` | [SHARED_STATE](architecture/SHARED_STATE.md) | candidate |
| `candidate` | [OPERAND_COMPRESSION](pipelines/OPERAND_COMPRESSION.md) | candidate implementation, unreleased |
| `candidate` | [SIX_DOMAIN_TYPES](domain/SIX_DOMAIN_TYPES.md) | candidate implementation, unreleased |
| `candidate` | [P4_DESIGN_CONTRACTS](domain/P4_DESIGN_CONTRACTS.md) | reviewable domain-contract implementation; no orchestration, operating grant or production publication |
| `candidate` | [SIX_DOMAIN_TYPES](changes/SIX_DOMAIN_TYPES.md) | implementation candidate, acceptance pending |
| `candidate` | [SIX_DOMAIN_REBUILD](changes/SIX_DOMAIN_REBUILD.md) | unreleased, acceptance pending |
| `candidate` | [SHARED_STATE](changes/SHARED_STATE.md) | candidate implementation, acceptance pending |
| `candidate` | [saddle_recovery](changes/saddle_recovery.md) | implementation-candidate |
| `candidate` | [FEATURE_GRAPH_EXACT_COUNT_FIXTURE](changes/FEATURE_GRAPH_EXACT_COUNT_FIXTURE.md) | test-only design; implementation and CI evidence tracked in the pull request |
| `proposed` | [DOMAIN_DEPENDENCY_GRAPH](domain/DOMAIN_DEPENDENCY_GRAPH.md) | proposed |
| `proposed` | [FRAMEWORK_PROFILES](domain/FRAMEWORK_PROFILES.md) | proposed |
| `proposed` | [REFINEMENT_PORT_HARMONIZATION](domain/REFINEMENT_PORT_HARMONIZATION.md) | proposed |
| `proposed` | [FAILURE_SEMANTICS](architecture/FAILURE_SEMANTICS.md) | proposed |
| `proposed` | [STAGING_AUTHORIZATION_RUNBOOK](data-governance/STAGING_AUTHORIZATION_RUNBOOK.md) | proposed |
| `proposed` | [DOMAIN_SCAFFOLD](domain/DOMAIN_SCAFFOLD.md) | unreviewed-scaffold |
| `proposed` | [P0_P3_CAPTURE](domain/P0_P3_CAPTURE.md) | capture-proposal |
| `proposed` | [VERSIONED_ENTITY_BOUNDARY](domain/VERSIONED_ENTITY_BOUNDARY.md) | implementation-proposal |
| `proposed` | [DOCUMENT_LIFECYCLE](domain/DOCUMENT_LIFECYCLE.md) | accepted requirements; implementation pending |
| `proposed` | [DRAWING_CONTROLLED_RELEASE](domain/DRAWING_CONTROLLED_RELEASE.md) | accepted workflow requirement; proposed contracts; not implemented |
| `proposed` | [CHALLENGE_APPEAL](architecture/CHALLENGE_APPEAL.md) | proposed design only; implementation and policy approval pending |
| `proposed` | [SOURCE_ADAPTER_BOUNDARY](architecture/SOURCE_ADAPTER_BOUNDARY.md) | design specification, not implemented ports or live wiring |
| `proposed` | [P4_INTEGRATION](architecture/P4_INTEGRATION.md) | planned integration only; stop at contract-review checkpoint |
| `research` | [GAUGE_PIPELINE](pipelines/GAUGE_PIPELINE.md) | research instrument (embedding_geometry); not operational forecast |
| `research` | [STOCHASTIC_PORT_HAMILTONIAN](pipelines/STOCHASTIC_PORT_HAMILTONIAN.md) | research |
| `blocked` | [0.10.0](releases/0.10.0.md) | candidate only; final enterprise information governance blocker OPEN; not released |
| `blocked` | [0.10.0-governance-blocker](releases/0.10.0-governance-blocker.md) | OPEN; blocks tag, release and public release-artifact publication |

## Rules

- `implemented` never means validated against real project records. See [Claims and limits](CLAIMS_AND_LIMITS.md).
- A page whose scope is only partly built is `partial`, and says which part.
- Generated reference pages under `contracts/` carry no status of their own. They take the status of their design page.
- "V1" in `domain/V1_DOMAIN.md`, `domain/V1_HANDOFF.md` and `domain/V1_REVIEW_CORRECTIONS.md` names the enterprise payload slice (`enterprise-v1.1`). It is not package version 1.0.

## Not claimed

- This mapping is a reading of each page's own status line. It grants no acceptance.
- No page is production ready.
