---
title: Glossary
version: 0.1.0
status: proposed
tags: [currentcraft, glossary, vocabulary]
---

# Glossary

> [!warning] Status: proposed draft
> Drafted from a read of the repository at commit `c830be0`. Nothing here was executed. Review before merging.
> The failure safeguards section was added on 2026-12-14, after pull request 74 merged.

Several words carry two meanings in this repository. Each meaning gets its own qualified term here. Use the qualified term in prose; a bare `port`, `contract`, `phase` or `storage` is ambiguous. For `gauge`, see the rule under [Gauge](#gauge).

## Contract

| Term | Meaning | Defined in |
| --- | --- | --- |
| **application contract** | A frozen Pydantic model that crosses an application boundary. Holds references, never arrays. | [Docs first](DOCS_FIRST.md) |
| **behavioural contract** | An assume-guarantee pair in the research sense. Proposed vocabulary only. | [Refinement and power-port harmonization](domain/REFINEMENT_PORT_HARMONIZATION.md) |

## Port

| Term | Meaning | Defined in |
| --- | --- | --- |
| **port** | An array-free Protocol declared in the application layer. Infrastructure supplies the adapter. | [Docs first](DOCS_FIRST.md) |
| **power port** | An effort and flow pair in the port-Hamiltonian research sense. Not a software interface. | [Refinement and power-port harmonization](domain/REFINEMENT_PORT_HARMONIZATION.md) |

## Gauge

| Term | Meaning | Defined in |
| --- | --- | --- |
| **read-only gauge** | An observed, measured state shown to a reader. It is never a control and never a model input. | [Gauge pipeline](pipelines/GAUGE_PIPELINE.md) |
| **embedding gauge** | The arbitrary choice of local frame at a node, inside the gauge slice only. A value that changes with it is bookkeeping. | [Gauge pipeline](pipelines/GAUGE_PIPELINE.md) |
| **invariant reading** | A gauge-slice value that survives the invariance battery: link, holonomy, charge, handedness break, loop winding, node gauges. | [Invariance matrix](INVARIANCE_MATRIX.md) |

The two senses are both kept. The coordinator accepted this rule on 2026-12-11:

- A bare "gauge" means **read-only gauge**. This is the default everywhere.
- **Embedding gauge** is used only inside the gauge slice. Names there such as "gauge choice", "gauge-dependent" and `gauge_dependent_max_change` carry this sense and are not renamed.
- The two connect in one place: only an invariant reading may be published as a read-only gauge.
- No page gives ports, contracts, gates or releases a gauge-theory reading.

## Phase

| Term | Meaning | Defined in |
| --- | --- | --- |
| **lifecycle phase** | A project phase in the domain model. Never the simulator's physics phase. | [L-system domain vocabulary](domain/LSYS_DOMAIN_VOCABULARY.md) |
| **inflow slice** | One value of the inflow sweep in the simulation pipeline. | [CNN to GNN pipeline](pipelines/CNN_GNN_PIPELINE.md) |
| **phase chart** | The angular chart used by the sparse phase splice. | [Sparse phase splice](pipelines/SPARSE_PHASE_SPLICE.md) |

## Storage

| Term | Meaning | Defined in |
| --- | --- | --- |
| **persistent store** | The repository ports and their PostgreSQL adapter. | [Persistence](architecture/PERSISTENCE.md) |
| **tensor store** | The store that holds arrays behind a `TensorRef`. | [CNN to GNN pipeline](pipelines/CNN_GNN_PIPELINE.md) |
| **storage function** | The energy function H in the port-Hamiltonian research sense. Always written with "function". | [Refinement and power-port harmonization](domain/REFINEMENT_PORT_HARMONIZATION.md) |

## Objects and resources

| Term | Meaning | Defined in |
| --- | --- | --- |
| **object** | A thing that a process acts on. Never a person. | [Process first](domain/PROCESS_FIRST.md) |
| **resource** | An employee, contributor or agent. A resource executes through a capability binding and is never an object or a grammar symbol. | [L-system domain vocabulary](domain/LSYS_DOMAIN_VOCABULARY.md) |
| **product definition** | Catalog identity of a product. | [V1 domain](domain/V1_DOMAIN.md) |
| **asset instance** | Physical identity of one item, with serial and installation facts. Bulk definitions have no instances. | [V1 domain](domain/V1_DOMAIN.md) |

## Identity

| Term | Meaning | Defined in |
| --- | --- | --- |
| **external reference** | A source business key held as namespace and key. Never a grammar symbol and never an internal ID. | [L-system domain vocabulary](domain/LSYS_DOMAIN_VOCABULARY.md) |
| **opaque handle** | A process-local public identifier for a document, task, subject or WBS item. | [HTTP documents](architecture/HTTP_DOCUMENTS.md) |

## Buffer and ring

| Term | Meaning | Defined in |
| --- | --- | --- |
| **buffer ring** | In the simulation: the closed orbit tracers settle onto, and how many it holds. Not approved as a domain buffer. | [CNN to GNN pipeline](pipelines/CNN_GNN_PIPELINE.md) |
| **ingest ring** | A bounded process-local ring with consumer cursors in ingestion. Not the durable recovery path. | [Ingestion](architecture/INGESTION.md) |

## Release words

| Term | Meaning | Defined in |
| --- | --- | --- |
| **possible** | The only rung L-system growth can reach. Not approval. | [Release ladder](domain/RELEASE_LADDER.md) |
| **candidate** | A proposed relation, label or production awaiting a human decision. | [Claims and limits](CLAIMS_AND_LIMITS.md) |
| **readiness** | A computed structural reading. Never a release. | [Release ladder](domain/RELEASE_LADDER.md) |
| **release** | A gate decision by a control-class process execution with an authority reference and computed evidence. | [Process first](domain/PROCESS_FIRST.md) |

## Result kinds

| Term | Meaning | Defined in |
| --- | --- | --- |
| **embedding_geometry** | The result kind of every plate, gauge and probe output. Geometry of embedded records, not process meaning and not a forecast. | [Claims and limits](CLAIMS_AND_LIMITS.md) |

## Run kinds

Proposed vocabulary. A bare "run" does not say which kind it is.

| Term | Meaning | Defined in |
| --- | --- | --- |
| **exploratory run** | A run whose pass criteria, profile or configuration were chosen or changed after results were visible. It may suggest a candidate. It supports no held-out or validation claim. | [Evaluation](architecture/EVALUATION.md) |
| **confirmatory run** | A run whose pass criteria and configuration were frozen before the run, on cases that were not used to choose them. The evaluation envelope records the freeze as `criteria_frozen_before_run`. | [Evaluation](architecture/EVALUATION.md) |

- A confirmatory run is still a measurement. It never confirms a relation, promotes a candidate or releases work.

## Failure safeguards

Proposed vocabulary. These five terms name behaviour under retry, crash and concurrent writers. They are not symmetry terms: "invariant" elsewhere in this glossary means a reading that survives a transformation.

| Term | Meaning | Defined in |
| --- | --- | --- |
| **atomicity** | A change is applied whole or not at all. It holds inside one store only. No transaction spans the shared-state file and the database, or PostgreSQL and the broker. | [Shared state](architecture/SHARED_STATE.md) |
| **optimistic concurrency** | A writer states the revision it read. The write is refused as stale if the revision has moved since. No lock is held while the writer works. | [Shared state](architecture/SHARED_STATE.md) |
| **backpressure** | Refusing new work at a stated bound, with an explicit reason, so that waiting work cannot grow without limit. A refusal is not a decision about the work. | [Failure semantics](architecture/FAILURE_SEMANTICS.md) |
| **immutability** | A value is not changed after it is made; a change makes a new value. Application contracts block attribute assignment only. A nested mapping inside one can still be changed. | [Failure semantics](architecture/FAILURE_SEMANTICS.md) |
| **structured concurrency** | Work started inside a scope finishes or is refused before the scope ends, and the scope reports what happened to each piece. It is not preemptive cancellation. | [Shared state](architecture/SHARED_STATE.md) |

## Not claimed

- No term here assigns process meaning to a geometric reading.
- Research terms are vocabulary, not implemented behaviour.
- No contract labels a run exploratory or confirmatory. The Evaluation page lists a field for whether criteria were frozen before the run, and none for whether the cases were held out.
- The failure safeguard terms are implemented in the shared-state slice only. Existing slices were not changed to meet them.
