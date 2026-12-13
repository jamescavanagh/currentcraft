# Change record: safeguards kernel in the shared package

Design source: [Safeguard adoption](../architecture/SAFEGUARD_ADOPTION.md), adoptions 1 and 2.

## Implemented

- `app.application.common.safeguards`: the eight safeguards, moved byte for byte from the shared-state slice.
- `app.application.shared_state.safeguards`: compatibility path that re-exports the same objects. No logic.
- `app.application.common.contracts._Frozen`: docstring corrected. It no longer says instances are hashable values; it says the model is frozen at the top level only and names `Snapshot` and `canonical_digest`.
- `tests/test_common_safeguards.py`: the kernel imports no application code; the old path hands out the same objects and holds no logic; a container field of a frozen contract changes in place and is not hashable; a snapshot keeps the observation.

## Not claimed

- No behaviour of `_Frozen` changed. Contracts with `dict` or `list` fields are still mutable in place.
- `docs/architecture/SHARED_STATE.md` still describes the kernel at its old path. The description of the kernel is correct; its location is this record.
- The existing test `test_safeguards_import_no_slice_so_they_can_move_to_common` still passes against the old path because it reads absolute imports only. The purity check that matters now is in `tests/test_common_safeguards.py`.
- No version change and no entry in the root changelog. Both are coordinator decisions.
