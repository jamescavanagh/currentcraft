"""Enforce per-module coverage floors from coverage.json. Floors live in pyproject.toml.

Run after `coverage json`. Line floors gate the build. A branch floor of null is report-only
until a measured baseline exists. A configured module missing from the report fails: an
unimported module would otherwise silently escape its floor.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11 is not a supported runtime.
    sys.exit("check_module_coverage requires Python 3.11+")

ROOT = Path(__file__).resolve().parents[1]


def load_floors(pyproject: Path) -> dict[str, dict]:
    config = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    floors = config.get("tool", {}).get("currentcraft", {}).get("coverage", {}).get("module_floors", {})
    if not floors:
        raise ValueError("no [tool.currentcraft.coverage.module_floors] configured")
    for path, floor in floors.items():
        line, branch = floor.get("line"), floor.get("branch")
        if not isinstance(line, (int, float)) or not 0 <= line <= 100:
            raise ValueError(f"{path}: line floor must be a percentage")
        if branch is not None and (not isinstance(branch, (int, float)) or not 0 <= branch <= 100):
            raise ValueError(f"{path}: branch floor must be a percentage or omitted")
    return floors


def _percent(covered: int, total: int) -> float:
    return 100.0 if total == 0 else 100.0 * covered / total


def check(report: dict, floors: dict[str, dict]) -> tuple[list[str], list[str]]:
    files = {Path(name).as_posix(): data["summary"] for name, data in report.get("files", {}).items()}
    lines, failures = [], []
    for path, floor in sorted(floors.items()):
        summary = next((s for name, s in files.items() if name == path or name.endswith("/" + path)), None)
        if summary is None:
            failures.append(f"{path}: not in coverage report (never imported?)")
            continue
        line = _percent(summary["covered_lines"], summary["num_statements"])
        branch = _percent(summary.get("covered_branches", 0), summary.get("num_branches", 0))
        line_floor, branch_floor = floor["line"], floor.get("branch")
        verdict = []
        if line < line_floor:
            verdict.append(f"line {line:.1f}% < {line_floor}%")
        if branch_floor is not None and branch < branch_floor:
            verdict.append(f"branch {branch:.1f}% < {branch_floor}%")
        shown = "report-only" if branch_floor is None else f"floor {branch_floor}%"
        lines.append(f"{'FAIL' if verdict else 'ok  '} {path}: line {line:.1f}% (floor {line_floor}%), "
                     f"branch {branch:.1f}% ({shown})")
        failures.extend(f"{path}: {v}" for v in verdict)
    return lines, failures


def main(argv: list[str]) -> int:
    report_path = Path(argv[1]) if len(argv) > 1 else ROOT / "coverage.json"
    floors = load_floors(ROOT / "pyproject.toml")
    lines, failures = check(json.loads(report_path.read_text(encoding="utf-8")), floors)
    print("\n".join(lines))
    if failures:
        print(f"{len(failures)} module coverage floor(s) not met:", *failures, sep="\n  ", file=sys.stderr)
        return 1
    print(f"OK: {len(floors)} module coverage floors met")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
