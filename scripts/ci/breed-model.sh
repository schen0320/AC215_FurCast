#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p reports/ci/breed-model
docker build --platform linux/amd64 -f containers/e2e/breed.Dockerfile -t furcast-ci:breed-tests . 2>&1 | tee reports/ci/breed-model/build.log
docker run --rm --network none --entrypoint python furcast-ci:breed-tests \
  -m unittest discover -s src/model-training/breed_identification/tests -v \
  2>&1 | tee reports/ci/breed-model/tests.log
