#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT"
mode="${1:-validate}"
shift || true
case "$mode" in
  validate)
    uv run --locked --project src/data-processor/pawpularity python src/data-processor/pawpularity/validate_pawpularity_outputs.py --out results/pawpularity/delivery/processed --photos results/pawpularity/delivery/Pawpularity_Photos_300.zip --report results/pawpularity/validation.json "$@"
    ;;
  train)
    uv run --locked --project src/model-training/pawpularity python src/model-training/pawpularity/pawpularity_baseline.py train --bundle results/pawpularity/delivery --output results/pawpularity/experiments/new_run "$@"
    ;;
  verify)
    uv run --locked --project src/model-training/pawpularity python src/model-training/pawpularity/verify_saved_model.py --bundle results/pawpularity/delivery --artifacts results/pawpularity/experiments/baseline_v1 "$@"
    ;;
  predict)
    uv run --locked --project src/model-training/pawpularity python src/model-deploy/pawpularity/predict.py --artifacts results/pawpularity/experiments/baseline_v1 "$@"
    ;;
  *) echo "Usage: $0 {validate|train|verify|predict} [arguments]" >&2; exit 2 ;;
esac
