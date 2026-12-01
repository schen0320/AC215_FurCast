#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p reports/ci/austin-model
# Nine MS4 suites use synthetic data; no GCS credentials or production weights.
uv run --locked --project src/model-training/austin_los python -m pytest \
  src/model-training/austin_los/tests/test_compare_ipcw.py \
  src/model-training/austin_los/tests/test_landmark_calibration.py \
  src/model-training/austin_los/tests/test_landmark_ipcw.py \
  src/model-training/austin_los/tests/test_preprocessor_contract.py \
  src/model-training/austin_los/tests/test_recalibrated_cox.py \
  src/model-training/austin_los/tests/test_temporal_cohorts.py \
  src/model-training/austin_los/tests/test_cox_final_eval.py \
  src/model-training/austin_los/tests/test_final_test_contract.py \
  src/model-training/austin_los/tests/test_recent_cox_selection.py \
  --junitxml=reports/ci/austin-model/junit.xml -v \
  2>&1 | tee reports/ci/austin-model/tests.log
