"""The per-module coverage gate: synthetic coverage reports only; coverage.py not required."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_module_coverage", ROOT / "scripts/check_module_coverage.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def report(path, covered, statements, branches=(0, 0)):
    return {"files": {path: {"summary": {"covered_lines": covered, "num_statements": statements,
                                         "covered_branches": branches[0], "num_branches": branches[1]}}}}


class ModuleCoverageGateTests(unittest.TestCase):
    floors = {"src/app/m.py": {"line": 90}}

    def test_configured_floors_load_and_name_real_modules(self):
        floors = gate.load_floors(ROOT / "pyproject.toml")
        self.assertTrue(floors)
        for path in floors:
            self.assertTrue((ROOT / path).is_file(), path)

    def test_meeting_the_floor_passes(self):
        lines, failures = gate.check(report("src/app/m.py", 9, 10), self.floors)
        self.assertEqual(failures, [])
        self.assertIn("report-only", lines[0])

    def test_below_line_floor_fails(self):
        _, failures = gate.check(report("src/app/m.py", 8, 10), self.floors)
        self.assertEqual(len(failures), 1)

    def test_branch_floor_is_enforced_only_when_set(self):
        low_branch = report("src/app/m.py", 10, 10, (1, 4))
        self.assertEqual(gate.check(low_branch, self.floors)[1], [])
        self.assertEqual(len(gate.check(low_branch, {"src/app/m.py": {"line": 90, "branch": 50}})[1]), 1)

    def test_absolute_report_paths_match_and_missing_modules_fail(self):
        self.assertEqual(gate.check(report("/runner/work/repo/src/app/m.py", 10, 10), self.floors)[1], [])
        self.assertIn("not in coverage report", gate.check({"files": {}}, self.floors)[1][0])

    def test_invalid_floor_values_are_rejected(self):
        import tempfile
        for body in ('line = 101', 'line = "high"', 'line = 90\nbranch = -1'):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "pyproject.toml"
                path.write_text(f'[tool.currentcraft.coverage.module_floors."src/app/m.py"]\n{body}\n')
                with self.assertRaises(ValueError):
                    gate.load_floors(path)


if __name__ == "__main__":
    unittest.main()
