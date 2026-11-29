#!/usr/bin/env bash
# Run from any directory; keep CI and developer commands identical.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p reports/ci/module-api
uv sync --locked --project src/module-api --python 3.12 2>&1 | tee reports/ci/module-api/setup.log
uv run --locked --project src/module-api ruff check --config src/module-api/pyproject.toml src/module-api scripts/ci/*.py 2>&1 | tee reports/ci/module-api/lint.log
uv run --locked --project src/module-api python -m pytest src/module-api/tests \
  --cov --cov-config=src/module-api/pyproject.toml \
  --cov-report=term-missing \
  --cov-report=xml:reports/ci/module-api/coverage.xml \
  --cov-report=html:reports/ci/module-api/html \
  --junitxml=reports/ci/module-api/junit.xml \
  2>&1 | tee reports/ci/module-api/tests.log
