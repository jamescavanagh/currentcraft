"""Dry run of the workspace plan on a JSON bundle. Reads one file, prints JSON, writes nothing.

Usage: python3 scripts/workspace_plan_dry_run.py tests/fixtures/workspace_plan/synthetic.json --region region.north
Design source: docs/architecture/WORKSPACE_PLAN.md. The output is a proposal for review, not an applied change.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.application.workspace_plan import prepare  # noqa: E402
from app.infrastructure.workspace_plan import load_bundle  # noqa: E402


def summary(report) -> dict:
    kinds: dict[str, int] = {}
    for command in report.plan.commands:
        kinds[command.kind] = kinds.get(command.kind, 0) + 1
    return {"region": report.region, "plan_digest": report.plan.digest(),
            "registry_digest": report.registry.digest(), "commands_by_kind": dict(sorted(kinds.items())),
            "findings": [f.model_dump(mode="json") for f in report.plan.findings],
            "dashboard": report.dashboard.model_dump(mode="json"),
            "meaning": "Proposed plan for review. Nothing was changed, approved or released."}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--region", required=True)
    parser.add_argument("--full", action="store_true", help="print the whole report, not the summary")
    args = parser.parse_args(argv)
    bundle = load_bundle(args.bundle)
    report = prepare(bundle, bundle, bundle, bundle.access_policy, bundle.sizing_policy, bundle.layout, args.region)
    out = report.model_dump(mode="json") if args.full else summary(report)
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
