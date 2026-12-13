"""Acceptance tests for the move of the safeguards kernel to app.application.common. Synthetic inputs only."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from pydantic import Field, JsonValue, ValidationError  # noqa: E402

from app.application.common import safeguards as kernel  # noqa: E402
from app.application.common.contracts import _Frozen  # noqa: E402
from app.application.shared_state import safeguards as old_path  # noqa: E402
from tests.test_simulation_layering import imports  # noqa: E402

KERNEL = ROOT / "src" / "app" / "application" / "common" / "safeguards.py"
OLD = ROOT / "src" / "app" / "application" / "shared_state" / "safeguards.py"


class Note(_Frozen):
    """Synthetic contract with a container field."""

    title: str = Field(description="Synthetic title.")
    payload: dict[str, JsonValue] = Field(description="Synthetic payload.")


class Kernel(unittest.TestCase):
    def test_kernel_is_pure_python_and_imports_no_application_code(self):
        mods = imports(KERNEL)
        self.assertFalse({m for m in mods if m.split(".")[0] in {"app", "pydantic", "numpy"}})
        self.assertFalse({m.split(".")[0] for m in mods} & {"os", "pathlib", "socket", "threading", "asyncio"})
        self.assertNotIn("from .", KERNEL.read_text(encoding="utf-8"))

    def test_every_listed_name_exists_in_the_kernel(self):
        self.assertEqual(len(kernel.SAFEGUARDS), 8)
        for _, _, names in kernel.SAFEGUARDS:
            for name in names:
                self.assertTrue(hasattr(kernel, name), name)

    def test_old_path_hands_out_the_same_objects(self):
        self.assertEqual(len(old_path.__all__), len(set(old_path.__all__)))
        for name in old_path.__all__:
            self.assertIs(getattr(old_path, name), getattr(kernel, name), name)
        listed = {name for _, _, names in kernel.SAFEGUARDS for name in names}
        self.assertLessEqual(listed, set(old_path.__all__))

    def test_old_path_holds_no_logic(self):
        text = OLD.read_text(encoding="utf-8")
        self.assertNotIn("def ", text)
        self.assertNotIn("class ", text)
        self.assertFalse(imports(OLD), "the old path may only re-export through one relative import")


class FrozenIsShallow(unittest.TestCase):
    """Reproduces the failure: a frozen contract changes after a holder has read it."""

    def test_fields_cannot_be_reassigned(self):
        note = Note(title="a", payload={"n": 1})
        with self.assertRaises(ValidationError):
            note.title = "b"

    def test_a_container_field_still_changes_in_place_and_is_not_hashable(self):
        note = Note(title="a", payload={"n": 1})
        held_by_a_later_task = note
        note.payload["n"] = 2
        self.assertEqual(held_by_a_later_task.payload["n"], 2)
        with self.assertRaises(TypeError):
            hash(note)

    def test_a_snapshot_keeps_the_observation(self):
        note = Note(title="a", payload={"n": 1})
        seen = kernel.Snapshot.of(note.model_dump(mode="json"))
        note.payload["n"] = 2
        self.assertEqual(seen.value()["payload"], {"n": 1})
        self.assertNotEqual(seen.digest, kernel.canonical_digest(note.model_dump(mode="json")))
        first = seen.value()
        first["payload"]["n"] = 99
        self.assertEqual(seen.value()["payload"], {"n": 1})

    def test_the_docstring_no_longer_claims_hashable_values(self):
        self.assertNotIn("hashable values", _Frozen.__doc__)
        self.assertIn("top level only", _Frozen.__doc__)


if __name__ == "__main__":
    unittest.main()
