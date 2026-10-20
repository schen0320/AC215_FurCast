#!/usr/bin/env bash
# Standalone Pawpularity train/verify or single-image inference.
set -euo pipefail
cd "$(dirname "$0")/.."
# Match bind-mount ownership on native Linux as well as Docker Desktop.
export FURCAST_UID="${FURCAST_UID:-$(id -u)}"
export FURCAST_GID="${FURCAST_GID:-$(id -g)}"
export RUN_ID="${RUN_ID:-pawpularity-$(date -u +%Y%m%dT%H%M%SZ)-$$}"
case "$RUN_ID" in .|..|*/*) echo 'RUN_ID must be one directory name' >&2; exit 2;; esac
export TEAM_OUTPUT_ROOT="${TEAM_OUTPUT_ROOT:-$PWD/artifacts/$RUN_ID}"
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-furcast-$(printf '%s' "$RUN_ID" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_-' '-')}"
export DATA_ROOT="${DATA_ROOT:-$PWD/artifacts/team-inputs}"
export SOURCE_ROOT="${SOURCE_ROOT:-$PWD/artifacts/drive-handoff/starter}"
export TEAM_MODELS_ROOT="${TEAM_MODELS_ROOT:-$TEAM_OUTPUT_ROOT}"
python3 scripts/sync_team_sources.py
[[ ! -e "$TEAM_OUTPUT_ROOT" ]] || { echo 'Choose a new RUN_ID/output directory' >&2; exit 2; }
case "${1:-}" in ''|predict) ;; *) echo 'Usage: bash scripts/run_pawpularity.sh [predict]' >&2; exit 2;; esac
if [[ "${1:-}" == predict ]]; then
  if [[ -z "${PAWPULARITY_MODEL_DIR:-}" && -f artifacts/pawpularity-latest.json ]]; then
    PAWPULARITY_MODEL_DIR="$(python3 -c 'import json; from pathlib import Path; print(json.loads(Path("artifacts/pawpularity-latest.json").read_text())["model_dir"])')"
  fi
  : "${PAWPULARITY_MODEL_DIR:?Set PAWPULARITY_MODEL_DIR}"
  : "${PAWPULARITY_IMAGE:?Set PAWPULARITY_IMAGE}"
  for name in encoder.pt head.npz metrics.json; do
    [[ -f "$PAWPULARITY_MODEL_DIR/$name" ]] || { echo "Missing model artifact: $name" >&2; exit 2; }
  done
  [[ -f "$PAWPULARITY_IMAGE" ]] || { echo 'Image not found' >&2; exit 2; }
  export PAWPULARITY_MODEL_DIR PAWPULARITY_IMAGE
  mkdir -p "$TEAM_OUTPUT_ROOT"
  docker compose build pawpularity-predict 2>&1 | tee "$TEAM_OUTPUT_ROOT/build.log"
  docker compose run --rm -T --no-deps pawpularity-predict | tee "$TEAM_OUTPUT_ROOT/prediction.json"
else
  if [[ -z "${PAWPULARITY_BUNDLE:-}" && ! -f artifacts/pawpularity-data-latest.json && ! -d artifacts/pawpularity/FurCast_Pawpularity_Processed_v1 ]]; then
    export PAWPULARITY_RAW_ZIP="${PAWPULARITY_RAW_ZIP:-$PWD/artifacts/pawpularity-download/delivery.download}"
    if [[ -f "$PAWPULARITY_RAW_ZIP" ]]; then
      TEAM_OUTPUT_ROOT="$PWD/artifacts/pawpularity-data-$RUN_ID" bash scripts/prepare_pawpularity_bundle.sh
    fi
  fi
  config="$(python3 scripts/pawpularity_setup.py)"
  PAWPULARITY_BUNDLE="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["bundle"])' "$config")"
  PAWPULARITY_MODEL_DIR="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["model_dir"])' "$config")"
  PAWPULARITY_MODE="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["mode"])' "$config")"
  export PAWPULARITY_BUNDLE PAWPULARITY_MODEL_DIR PAWPULARITY_MODE
  mkdir -p "$TEAM_OUTPUT_ROOT"
  cp team_sources.json "$TEAM_OUTPUT_ROOT/team_sources.json"
  docker compose build pawpularity 2>&1 | tee "$TEAM_OUTPUT_ROOT/build.log"
  docker compose run --rm -T --no-deps pawpularity 2>&1 | tee "$TEAM_OUTPUT_ROOT/containers.log"
  python3 -c 'import json,os; from pathlib import Path; p=Path(os.environ["TEAM_OUTPUT_ROOT"])/"pawpularity/model"; Path("artifacts/pawpularity-latest.json").write_text(json.dumps({"model_dir":str(p.resolve())},indent=2))'
fi
echo "Pawpularity finished; evidence: $TEAM_OUTPUT_ROOT"
