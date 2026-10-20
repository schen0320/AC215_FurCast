#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Match bind-mount ownership on native Linux as well as Docker Desktop.
export FURCAST_UID="${FURCAST_UID:-$(id -u)}"
export FURCAST_GID="${FURCAST_GID:-$(id -g)}"
export DATA_ROOT="${DATA_ROOT:-$PWD/artifacts/team-inputs}"
export SOURCE_ROOT="${SOURCE_ROOT:-$PWD/artifacts/drive-handoff/starter}"
export PREPROCESS_OUTPUT_ROOT="${PREPROCESS_OUTPUT_ROOT:-$PWD/artifacts/preprocessing-$(date -u +%Y%m%dT%H%M%SZ)-$$}"
export BREED_PREPARED_DIR="${BREED_PREPARED_DIR:-$PWD/artifacts/breed-prepared}"
export ADOPTION_PREPROCESS_MODE="${ADOPTION_PREPROCESS_MODE:-prepared}"
case "$ADOPTION_PREPROCESS_MODE" in raw|prepared) ;; *) echo 'ADOPTION_PREPROCESS_MODE must be raw or prepared' >&2; exit 2;; esac
python3 scripts/sync_team_sources.py
mkdir -p "$PREPROCESS_OUTPUT_ROOT" "$BREED_PREPARED_DIR"
services=("${@:-}")
if [[ $# == 0 ]]; then services=(breed-preprocessing adoption-preprocessing); fi
for service in "${services[@]}"; do
  case "$service" in breed-preprocessing|adoption-preprocessing) ;; *) echo "Unknown service: $service" >&2; exit 2;; esac
  mkdir -p "$PREPROCESS_OUTPUT_ROOT/${service%-preprocessing}"
  docker compose -f compose.preprocessing.yaml build "$service"
  docker compose -f compose.preprocessing.yaml run --rm "$service" 2>&1 | tee "$PREPROCESS_OUTPUT_ROOT/$service.log"
  if [[ "$service" == breed-preprocessing ]]; then cp "$BREED_PREPARED_DIR/preprocessing.json" "$PREPROCESS_OUTPUT_ROOT/breed-preprocessing.json"; fi
done
echo "Preprocessing evidence: $PREPROCESS_OUTPUT_ROOT"
