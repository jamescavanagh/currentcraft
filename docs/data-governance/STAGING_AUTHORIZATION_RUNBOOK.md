---
title: Staging authorization and incident response
version: 0.1.0
tags: [data-governance, authorization, staging, incident-response]
status: proposed
---

# Staging authorization and incident response

> [!note]
> Proposed deployment gate and ownership model, not implementation or approval. Use real staging identities against synthetic fixtures only. Do not place production records, named contacts, tenant configuration, tokens, or internal evidence links in this repository. See the [data policy](../../DATA_POLICY.md).

## Security boundary

Source acquisition permission is not query permission. The collector has a separate identity and cannot query the graph. Authenticate API requests with a maintained Entra token validator configured for the staging tenant, issuer, API audience, signing keys, and token lifetime. Restrict approved clients and distinguish delegated scopes from application roles. Do not fall back to the shared local token. An agent acts within the caller's scope; a scheduled job gets its own narrow application role.

Authorize a named query against current server-side project and work-package access, its policy-approved fields and relationships, and the caller's requested subset. Enforce field, date, traversal, and row limits. Filter before traversing, counting, or summarizing. Do not return or hint at inaccessible records. Historical snapshots use current authorization, not historical grants.

## Deployment checklist

- [ ] Pin the build and policy version. Name the duty responder and backup, staging operator, application maintainer, and pilot data owner in a private roster. Agree on the revocation window and how to disable the route.
- [ ] Configure staging token validation and seed two synthetic projects, an assigned work package, current and historical snapshots, assigned and unassigned users, a snapshot job, and a separate collector identity. Leave agent access off unless delegation is ready to test.
- [ ] Verify valid staging tokens work and wrong-audience, wrong-tenant, expired, and unapproved-client tokens do not. Confirm there is no shared-token fallback.
- [ ] Verify `review_drawing_revisions` returns only allowed fields for the assigned work package. Test a narrower request. Deny unauthorized discovery through direct links, search, and counts, and deny cross-project, export, and over-limit queries.
- [ ] Verify the snapshot job can read health only, the collector cannot query, and an enabled agent cannot widen the caller's scope.
- [ ] Revoke a work-package assignment. Retry with the same still-valid token against current and historical snapshots, including warm caches. Deny within the agreed window.
- [ ] Verify one durable `graph.query.authorization` event per decision. Record request ID, UTC timestamp, policy version, allowlisted query name, decision, fixed reason, and pseudonymous actor for a validated identity only. No tokens, raw claims, free-form parameters, payloads, or source identifiers.
- [ ] Correlate executed queries with `graph.query.completed` using the request ID. Record status and permitted opaque scope references and row count in the restricted audit system. An allow proves authorization, and completion proves server execution, not client receipt. Test success, empty, error, and missing completion cases.
- [ ] Interrupt audit writes. Verify no graph response is released without the required audit records, and alert through independent monitoring. Restore and reconcile before reopening.
- [ ] Save a private, sanitized receipt with pinned versions, expected and observed outcomes, request IDs, and revocation timing. No-go for unauthorized discovery, stale access past the agreed window, or graph data returned without the required audit records.

## Incident ownership and handoffs

| Signal or handoff | Accountable role | Action and exit criteria |
| --- | --- | --- |
| Alert to triage | IT duty responder | Acknowledge, assess severity, and name one incident lead. Isolated expected denials stay in the audit record. Repeated suspicious denials or a spike after a rollout warrant investigation. |
| Suspect client, token, or service identity | Identity administrator | Preserve identity evidence, verify effective grants and client configuration, and restrict the affected identity when warranted. Report containment to the incident lead. |
| Unexpected allow, revocation failure, or audit gap | Staging operator | Disable affected routes or keep them blocked. Preserve restricted application and audit evidence. Inform the incident lead immediately and hand the technical investigation to the application maintainer. |
| Technical investigation and fix | Application maintainer | Correlate decisions and completion, establish what the API returned if supported by evidence, fix and retest on the pinned build, and hand back a sanitized receipt. |
| Intended access and business impact | Pilot data owner | Confirm the intended audience and scope, assess project impact, and sign off on policy corrections. Route possible real-data exposure through the designated security/privacy process; do not infer a disclosure from an allow event alone. |
| Reopen and close | IT incident lead | Reopen only after the maintainer supplies passing regression and audit evidence, the operator verifies containment can be lifted, and the data owner confirms any access-policy change. Record the decision and follow-up owner. |

The sender owns the handoff until the receiver acknowledges. Include request ID, UTC window, policy version, known impact, containment taken, and the decision needed. Do not attach tokens or result payloads.

## Not claimed

This page does not add Entra integration, authorization middleware, deployment configuration, durable audit storage, independent alerting, or any real-data access. The staging checklist is acceptance work, not evidence that the checks ran. Named owners and contact details belong only in the private roster.
