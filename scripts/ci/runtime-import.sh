#!/usr/bin/env bash
set -euo pipefail
target="$1"
case "$target" in
  gateway) smoke='from furcast_serving.gateway import app' ;;
  breed) smoke='from breed_identification.predict import BreedPredictor' ;;
  pawpularity) smoke='from pawpularity_baseline import PhotoPredictor' ;;
  austin) smoke='from server import make_predictor; from los_cox_deploy.scripts.predict_sample import predict_animals' ;;
  *) echo "Unknown target: $target" >&2; exit 2 ;;
esac
docker run --rm --network none --entrypoint python "furcast-ci:$target" \
  -c "import os, pwd; assert os.getuid() == 65532; assert pwd.getpwuid(os.getuid()).pw_name == 'furcast'; $smoke"
