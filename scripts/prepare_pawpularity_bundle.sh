#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Match bind-mount ownership on native Linux as well as Docker Desktop.
export FURCAST_UID="${FURCAST_UID:-$(id -u)}"
export FURCAST_GID="${FURCAST_GID:-$(id -g)}"
export TEAM_OUTPUT_ROOT="${TEAM_OUTPUT_ROOT:-$PWD/artifacts/pawpularity-data-$(date -u +%Y%m%dT%H%M%SZ)-$$}"
[[ ! -e "$TEAM_OUTPUT_ROOT" ]] || { echo 'Choose a new data rebuild output directory' >&2; exit 2; }
export PAWPULARITY_RAW_ZIP="${PAWPULARITY_RAW_ZIP:-$PWD/artifacts/pawpularity-download/delivery.download}"
export SOURCE_ROOT="${SOURCE_ROOT:-$PWD/artifacts/drive-handoff/starter}"
export DATA_ROOT="${DATA_ROOT:-$PWD/artifacts/team-inputs}"
export TEAM_MODELS_ROOT="$TEAM_OUTPUT_ROOT"
[[ -f "$PAWPULARITY_RAW_ZIP" ]] || { echo 'Set PAWPULARITY_RAW_ZIP to the original authorized ZIP' >&2; exit 2; }
python3 scripts/sync_team_sources.py
mkdir -p "$TEAM_OUTPUT_ROOT"
cp team_sources.json "$TEAM_OUTPUT_ROOT/team_sources.json"
docker compose build pawpularity-preprocess 2>&1 | tee "$TEAM_OUTPUT_ROOT/build.log"
docker compose run --rm -T --no-deps pawpularity-preprocess 2>&1 | tee "$TEAM_OUTPUT_ROOT/preprocessing.log"
python3 -c 'import json,os; from pathlib import Path; p=Path(os.environ["TEAM_OUTPUT_ROOT"])/"bundle"; Path("artifacts/pawpularity-data-latest.json").write_text(json.dumps({"bundle":str(p.resolve())},indent=2))'
echo "Frozen Pawpularity bundle ready: $TEAM_OUTPUT_ROOT/bundle"
