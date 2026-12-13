#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p reports/ci/austin-model
# Includes synthetic data/model/deployment/workflow regressions. Real-data checks
# explicitly skip in a clean checkout without DVC assets; retain skip reasons.
uv run --locked --project src/model-training/austin_los --group ci python -m pytest \
  -c src/model-training/austin_los/pyproject.toml \
  src/data-collector/austin_los/tests \
  src/data-processor/austin_los/tests \
  src/model-training/austin_los/tests \
  src/model-deploy/austin_los/tests \
  src/ml-workflow/austin_los/tests \
  --junitxml=reports/ci/austin-model/junit.xml -ra -v \
  2>&1 | tee reports/ci/austin-model/tests.log
