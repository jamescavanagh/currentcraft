#!/usr/bin/env bash
# Required real-framework gate before PR 3 acceptance. NOT executed in this handoff runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="${PWD}/src${PYTHONPATH:+:${PYTHONPATH}}"
python3 -c 'import fastapi, starlette, httpx; print("Real HTTP test dependencies available")'
python3 -m unittest discover -s tests -p 'simulation_http_runtime_checks.py' -v
python3 scripts/gen_openapi.py
python3 scripts/gen_openapi.py --check
python3 scripts/check_release.py
# Full public CI + governing-toolkit acceptance are separate mandatory acceptance gates.
