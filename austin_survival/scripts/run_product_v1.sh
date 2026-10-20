#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
export FURCAST_ROOT="${FURCAST_ROOT:-${PROJECT_ROOT}}"
PYTHON="${PYTHON:-python}"

exec "${PYTHON}" "${PROJECT_ROOT}/scripts/run_product_v1.py" \
  --config "${PROJECT_ROOT}/configs/product_v1.yaml"