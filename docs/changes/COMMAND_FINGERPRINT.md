# Change record: command key bound to its request

Design source: [Safeguard adoption](../architecture/SAFEGUARD_ADOPTION.md), adoption 3.

## Implemented

- `app.application.persistence.services.run_once`: optional `fingerprint`. With it, the command and a `command.binding` aggregate commit in one unit of work, a replay must carry the same command type and fingerprint, and a different request under the same id raises `CommandKeyReuse` and does nothing.
- `request_fingerprint`, `binding_id`, `BINDING_TYPE`, `BINDING_NAMESPACE`, `CommandKeyReuse` in the same module.
- `tests/test_command_fingerprint.py`: reproduces the unbound replay that answers a different request, then covers replay, key reuse, a changed command type, a command recorded without a binding, rollback of command and binding together, malformed fingerprints, and unchanged behaviour without a fingerprint. The binding namespace and one binding id are pinned.

## Not claimed

- Calls without `fingerprint` behave as in 0.10.0 and compare nothing. The protection is opt-in.
- Run against the in-memory unit of work only. Not run against PostgreSQL or the DuckDB stand-in; the binding uses the existing aggregate tables and adds no migration.
- Two first attempts that race are left to the existing uniqueness of the command log and the create-only save of the binding. No test here races them.
- The P4 admission design is not implemented. `docs/architecture/P4_INTEGRATION.md` and `docs/domain/P4_DESIGN_CONTRACTS.md` still say that `run_once` does not compare fingerprints, which remains true for a call without one.
- The new names are not re-exported from `app.application.persistence`. Import them from `.services`.
