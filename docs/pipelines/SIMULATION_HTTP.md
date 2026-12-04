---
title: Read-only contract simulation API
version: 0.1.1
status: WIP source scaffold; HTTP/OpenAPI execution pending real dependencies
---
# PR 3: read-only API shell

Depends on PR 1 and PR 2. Follow the existing shared-bearer dependency and sanitised
error handlers. Register routes under /v1. Use simulation_schemas.py because schemas.py
already exists; do not convert that module into a package. Infrastructure imports only
in HTTP wiring. The service is opt-in in Container and disabled by default (503).

POST /simulations/contract-paths evaluates a server-resolved, synthetic opaque contract
snapshot with selected clauses and submitted synthetic policies. Requests cannot replace
baseline contracts or read arbitrary source IDs. Snapshot provider is a read-only application
port. There is no default invented baseline, demo server data or live ERP mapping.
GET /simulations/contracts/{contract_id}/fulfillment-summary returns modeled baseline
readings for selected active clauses. Neither endpoint stages holds or outbox events.
Legacy persist_escalation=True is rejected by the closed DTO; staging requires a separate
future explicit authority-checked command.

Input cost data are synthetic only, bounded by closed validated contracts. Public IDs
must match opaque syntax; the provider guarantees no raw source identifiers. Results
retain explicit method, snapshot/model provenance, unresolved mass, guardrail reasons
and fixed no-authority flags. Worker thread calls prevent blocking the async event loop;
cooperative budgets are not hard cancellation of NumPy calls.

No migration, NATS provisioning, ledger change or ERP mutation is introduced by these
routes or optional wiring. Existing application startup behavior remains unchanged.
Schemas are generated from models. Full docs/contracts/OPENAPI.json MUST be generated
with the real FastAPI app and checked before this PR is mergeable. It is intentionally
not hand-written or replaced by a lookalike OpenAPI document in this source scaffold.

Required real-environment checks: shared bearer 401/403 behavior as existing security
defines; opt-in service 503; opaque not-found 404; closed validation 422; both routes
200 with fixtures; no-store response; dependency override; unchanged baseline versions;
no persistence events; generated OpenAPI drift; full ci_public.sh; dmgov accept .

## Revision 2: explicit pinned provider and real offline replay

HTTP wiring supplies build_pinned_simulation_service(snapshot_assets) as a separate
explicit opt-in composition helper. It uses the generic provider from PR2 with
ContractSnapshot.model_validate_json and exact opaque contract identity. Default
startup still leaves simulations disabled. The full wiring module has not been executed
in the partial-source environment; direct provider/service/NumPy integration HAS run.

Provider or server-side decoding failures become a sanitized SnapshotReadError, mapped
to HTTP 503 in route source. Unknown handles remain 404; invalid client DTOs remain 422.
Actual HTTP behavior remains pending real FastAPI tests, not inferred from static checks.

The offline replay CLI accepts explicit snapshot bytes, an expected artifact pin, a
closed request DTO and a NEW output path. It bounds reads, runs the actual NumPy solver,
emits a clearly labeled offline report and refuses overwrites. It does not bind a server,
exercise HTTP authentication or emit events. Included fixtures are synthetic only; their
artifact-pin JSON is a CLI test index, not a registered REF ingestion contract.
