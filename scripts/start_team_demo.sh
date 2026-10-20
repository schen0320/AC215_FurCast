#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Match bind-mount ownership on native Linux as well as Docker Desktop.
export FURCAST_UID="${FURCAST_UID:-$(id -u)}"
export FURCAST_GID="${FURCAST_GID:-$(id -g)}"
python3 scripts/sync_team_sources.py
export DATA_ROOT="${DATA_ROOT:-$PWD/artifacts/team-inputs}"
export SOURCE_ROOT="${SOURCE_ROOT:-$PWD/artifacts/drive-handoff/starter}"
export TEAM_OUTPUT_ROOT="${TEAM_OUTPUT_ROOT:-$PWD/artifacts/team-demo}"
export TEAM_MODELS_ROOT="${TEAM_MODELS_ROOT:-$TEAM_OUTPUT_ROOT}"
mkdir -p "$TEAM_OUTPUT_ROOT"
docker compose -p furcast-team-demo --profile api up -d --build --wait breed-api
echo "Breed upload page: http://127.0.0.1:${BREED_PORT:-8000}"
