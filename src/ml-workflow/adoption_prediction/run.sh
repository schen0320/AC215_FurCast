#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src/model-training/adoption_prediction"
project=src/model-training/adoption_prediction
mode="${1:-train}"; shift || true
case "$mode" in
  train) uv run --locked --project "$project" python -m adoption_training --data-dir "${ADOPTION_DATA_DIR:-results/adoption_prediction/prepared}" --output-dir results/adoption_prediction/experiments "$@" ;;
  test-code) uv run --locked --project "$project" python -m unittest discover -s "$project/tests" -v ;;
  predict) uv run --locked --project "$project" python src/model-deploy/adoption_prediction/predict.py --data-dir "${ADOPTION_DATA_DIR:-results/adoption_prediction/prepared}" "$@" ;;
  *) echo 'Usage: run.sh {train|test-code|predict} [arguments]' >&2; exit 2 ;;
esac
