#!/usr/bin/env bash
# Execute tests in the built service image; no cloud credentials or model weights.
set -euo pipefail
cd "$(dirname "$0")/../.."
target="$1"
case "$target" in
  gateway|breed|pawpularity|austin)
    docker run --rm --network none -v "$PWD:/workspace:ro" -w /workspace \
      --entrypoint python "furcast-ci:$target" \
      -m unittest discover -s /workspace/src/distributed-inference/tests -p 'test_unit.py' -v
    docker run --rm --network none -v "$PWD:/workspace:ro" -w /workspace \
      --entrypoint python "furcast-ci:$target" \
      -m unittest discover -s /workspace/src/distributed-inference/tests -p 'test_adapters.py' -v
    ;;
  firebase-bff)
    docker build -t furcast-ci:firebase-bff src/firebase-bff
    docker run --rm --network none -v "$PWD/src/firebase-bff/tests:/suite:ro" \
      -e PYTHONPATH=/app:/suite --entrypoint python furcast-ci:firebase-bff \
      -m unittest discover -s /suite -p 'test_*.py' -v
    ;;
  collector)
    docker build -f src/data-collector/Dockerfile -t furcast-ci:collector .
    docker run --rm --network none --entrypoint python furcast-ci:collector \
      -m unittest discover -s tests -p 'test_*.py' -v
    ;;
  *) echo "Unknown container: $target" >&2; exit 2 ;;
esac
