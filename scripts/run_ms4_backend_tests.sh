#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
module_python="${FURCAST_MODULE_TEST_PYTHON:-src/module-api/.venv/bin/python}"
austin_python="${FURCAST_AUSTIN_TEST_PYTHON:-src/model-training/austin_los/.venv/bin/python}"
bff_python="${FURCAST_BFF_TEST_PYTHON:-src/firebase-bff/.venv/bin/python}"
report_dir="${FURCAST_CI_REPORT_DIR:-$PWD/reports/ci/backend}"
mkdir -p "$report_dir"
export COVERAGE_RCFILE="$PWD/src/distributed-inference/coverage.ini"
export COVERAGE_FILE="$report_dir/.coverage"
export PYTHONDONTWRITEBYTECODE=1
export FURCAST_CI_NETWORK_LOG_DIR="$report_dir/network"
"$module_python" -m coverage erase
status=0
PYTHONPATH="src/distributed-inference:src/distributed-inference/tests:src/module-api:src/model-deploy/austin_los${PYTHONPATH:+:$PYTHONPATH}" \
  "$module_python" -m coverage run -m unittest discover -s src/distributed-inference/tests -v 2>&1 | tee "$report_dir/distributed-tests.log" || status=1
PYTHONPATH="src/module-api${PYTHONPATH:+:$PYTHONPATH}" \
  "$module_python" -m coverage run -m pytest src/module-api/tests --junitxml="$report_dir/module-api.xml" -v 2>&1 | tee "$report_dir/module-api-tests.log" || status=1
"$austin_python" -m coverage run -m unittest discover -s src/deploy/cloud-run/austin -v 2>&1 | tee "$report_dir/austin-tests.log" || status=1
# These modules are included in the backend coverage denominator; execute their
# existing deployment and orchestration regressions in the same coverage run.
"$austin_python" -m coverage run -m pytest -c src/model-training/austin_los/pyproject.toml \
  src/model-deploy/austin_los/tests src/ml-workflow/austin_los/tests \
  --junitxml="$report_dir/austin-release.xml" -v 2>&1 | tee "$report_dir/austin-release-tests.log" || status=1
PYTHONPATH="src/firebase-bff${PYTHONPATH:+:$PYTHONPATH}" \
  "$bff_python" -m coverage run -m unittest discover -s src/firebase-bff/tests -v 2>&1 | tee "$report_dir/bff-tests.log" || status=1
"$module_python" -m coverage combine || status=1
"$module_python" -m coverage json -o "$report_dir/coverage.json" || status=1
"$module_python" scripts/ci/coverage_gaps.py "$report_dir/coverage.json" "$report_dir/test-gaps.md" \
  --revision "$(git rev-parse HEAD)" || status=1
# Keep repository-relative paths so both BFF and module API app.py appear in XML.
printf '[run]\nrelative_files = True\n' > "$report_dir/xml.ini"
"$module_python" -m coverage xml --rcfile="$report_dir/xml.ini" -o "$report_dir/coverage.xml" || status=1
"$module_python" -m coverage html -d "$report_dir/html" || status=1
"$module_python" -m coverage report 2>&1 | tee "$report_dir/coverage.txt" || status=1
exit "$status"
