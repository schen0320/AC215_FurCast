#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
command -v docker >/dev/null || { echo 'Docker is required for the container demonstration.' >&2; exit 2; }
docker info >/dev/null
for p in raw/pawpularity.zip results/pawpularity/reference/breed_fingerprints.csv results/pawpularity/reference/petfinder_fingerprints.csv; do
  test -f "$p" || { echo "Missing $p. Restore the DVC inputs first." >&2; exit 2; }
done
export FURCAST_RUN_DIR="${FURCAST_RUN_DIR:-$ROOT/outputs/ms2/$(date -u +%Y%m%dT%H%M%SZ)}"
test ! -e "$FURCAST_RUN_DIR" || { echo 'Use a fresh FURCAST_RUN_DIR to preserve existing experiments.' >&2; exit 2; }
mkdir -p "$FURCAST_RUN_DIR"
# Keep optional Adoption outputs within this fresh team demonstration run.
export ADOPTION_OUTPUT_DIR="${ADOPTION_OUTPUT_DIR:-$FURCAST_RUN_DIR/adoption}"
printf 'Run directory: %s\nDemo: http://localhost:%s\n' "$FURCAST_RUN_DIR" "${FURCAST_PORT:-8080}"
docker compose "$@" up --build -d --wait --wait-timeout 1800
docker compose ps -a | tee "$FURCAST_RUN_DIR/compose-status.txt"
docker compose logs --no-color > "$FURCAST_RUN_DIR/compose.log"
