#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo 'Docker with the Compose plugin is required.' >&2
  exit 2
fi
if python3 -c 'import sys' >/dev/null 2>&1; then
  PYTHON_BIN=python3
elif python -c 'import sys' >/dev/null 2>&1; then
  PYTHON_BIN=python
else
  echo 'Python 3 is required to materialize pinned sources and summarize evidence.' >&2
  exit 2
fi
if [[ -z "${OXFORD_IMAGE_ROOT:-}" || ! -d "$OXFORD_IMAGE_ROOT/images" ]]; then
  echo 'Set OXFORD_IMAGE_ROOT to the extracted Oxford root containing images/.' >&2
  exit 2
fi

export RUN_ID="${RUN_ID:-breed-$(date -u +%Y%m%dT%H%M%SZ)-$$}"
case "$RUN_ID" in .|..|*/*) echo 'RUN_ID must be one directory name.' >&2; exit 2;; esac
export TEAM_OUTPUT_ROOT="${TEAM_OUTPUT_ROOT:-$PWD/artifacts/$RUN_ID}"
if [[ -e "$TEAM_OUTPUT_ROOT" ]]; then
  echo 'Choose a new RUN_ID or TEAM_OUTPUT_ROOT; evaluated runs are never overwritten.' >&2
  exit 2
fi

# Compose parses the whole team file. These portable defaults satisfy the other
# services' declarations without starting or mounting those services.
export DATA_ROOT="${DATA_ROOT:-$PWD/artifacts/team-inputs}"
export SOURCE_ROOT="${SOURCE_ROOT:-$PWD/artifacts/drive-handoff/starter}"
export TEAM_MODELS_ROOT="${TEAM_MODELS_ROOT:-$TEAM_OUTPUT_ROOT/models}"
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-furcast-$(printf '%s' "$RUN_ID" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_-' '-')}"

"$PYTHON_BIN" scripts/sync_team_sources.py
mkdir -p "$TEAM_OUTPUT_ROOT/breed"
compose() { docker compose -f compose.yaml "$@"; }
save_evidence() {
  result=$?
  compose --profile breed-validation ps -a > "$TEAM_OUTPUT_ROOT/container-status.txt" 2>&1 || true
  printf 'run_id=%s\ncompose_project=%s\nexit_code=%s\n' "$RUN_ID" "$COMPOSE_PROJECT_NAME" "$result" > "$TEAM_OUTPUT_ROOT/status.txt"
  echo "Breed container evidence: $TEAM_OUTPUT_ROOT"
}
trap save_evidence EXIT

compose --profile breed-validation config --quiet
compose build breed-evaluate 2>&1 | tee "$TEAM_OUTPUT_ROOT/build.log"
compose --profile breed-validation run --rm breed-tests 2>&1 | tee "$TEAM_OUTPUT_ROOT/tests.log"
compose --profile breed-validation run --rm breed-data-audit 2>&1 | tee "$TEAM_OUTPUT_ROOT/data-audit.log"
compose run --rm breed-evaluate 2>&1 | tee "$TEAM_OUTPUT_ROOT/external-evaluation.log"
compose --profile breed-validation run --rm breed-test-evaluate 2>&1 | tee "$TEAM_OUTPUT_ROOT/oxford-test-evaluation.log"

"$PYTHON_BIN" - "$TEAM_OUTPUT_ROOT" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
oxford = json.loads((root / "breed/oxford-test/test_metrics.json").read_text())
external = json.loads((root / "breed/external-commons/metrics.json").read_text())
(root / "breed-validation-summary.json").write_text(json.dumps({
    "status": "passed",
    "oxford_test": {key: oxford[key] for key in ("samples", "accuracy", "top3_accuracy", "macro_f1")},
    "external_commons": {key: external[key] for key in ("scored", "top1_accuracy", "top3_accuracy", "macro_f1")},
    "checkpoint_sha256": oxford["checkpoint_sha256"],
    "manifest_sha256": oxford["manifest_sha256"],
}, indent=2) + "\n")
PY
