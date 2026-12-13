#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT"
mode="${1:-train}"
if [ "$#" -gt 0 ]; then shift; fi
# Compatibility entry point; model execution stays in Docker.
case "$mode" in
  train) target=adoption-train ;;
  test) target=adoption-evaluate-test ;;
  test-code) target=adoption-test ;;
  predict) target=adoption-predict ;;
  workflow) target=adoption-workflow ;;
  *) echo 'Usage: run.sh {train|test|test-code|predict|workflow} [RUN=name]' >&2; exit 2 ;;
esac
exec make "$target" "$@"
