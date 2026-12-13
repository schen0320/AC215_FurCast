#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
component="$1"
context=.
case "$component" in
  preprocessing) dockerfile=src/data-processor/pawpularity/Dockerfile; check="python -m unittest discover -s /app -p 'test_*.py' -v" ;;
  photo-training) dockerfile=src/model-training/pawpularity/Dockerfile; check="python -m unittest discover -s /app -p 'test_*.py' -v" ;;
  *) echo "Unknown component: $component" >&2; exit 2 ;;
esac
report="reports/ci/training-$component"
mkdir -p "$report"
docker build --progress=plain -f "$dockerfile" -t "furcast-check:$component" "$context" 2>&1 | tee "$report/build.log"
docker run --rm --network none --entrypoint /bin/sh "furcast-check:$component" -c "$check" 2>&1 | tee "$report/tests.log"
