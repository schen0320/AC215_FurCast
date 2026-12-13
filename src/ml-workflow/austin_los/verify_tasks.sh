#!/bin/sh
# Run the five independent task entrypoints on isolated fictional data.
# Inside Docker: TASK_REPO=/app; local: use the locked Python environment on PATH.
set -eu
repo=${TASK_REPO:-$(pwd)}
out=${1:?Pass a NEW absolute output directory}
export PYTHONPATH="$repo/src/data-collector${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MPLBACKEND=Agg
python -m austin_los.ms5_task --mode simulated --out "$out/raw"
python -m los_cox_data.ms5_task --raw "$out/raw" --out "$out/prepared" --mode simulated \
  --config "$repo/src/data-processor/austin_los/configs/ms5.json" \
  --historical-ids "$repo/src/model-training/austin_los/splits/test_ids_v1.csv"
python -m los_cox.retrain --prepared "$out/prepared" --out "$out/candidate"
python -m los_cox_deploy.release --prepared "$out/prepared" --candidate "$out/candidate" \
  --out "$out/evaluated" --run-id isolated-task-demo \
  --config "$repo/src/model-training/austin_los/configs/promotion.json"
python -m los_cox_deploy.archive_task --raw "$out/raw" --prepared "$out/prepared" \
  --evaluated "$out/evaluated" --out "$out/archive"
