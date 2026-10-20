#!/usr/bin/env bash
# A one-command run which checks every job, not just the last container.
set -euo pipefail
export COMPOSE_FILE=compose.reference.yaml
cd "$(dirname "$0")/.."
# Match bind-mount ownership on native Linux as well as Docker Desktop.
export FURCAST_UID="${FURCAST_UID:-$(id -u)}"
export FURCAST_GID="${FURCAST_GID:-$(id -g)}"
if [[ -z "${RUN_ID:-}" ]]; then
  export RUN_ID="baseline-$(date -u +%Y%m%dT%H%M%SZ)-$$"
fi
case "$RUN_ID" in
  .|..|*/*) echo 'RUN_ID must be one directory name' >&2; exit 2 ;;
esac
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-furcast-$(printf '%s' "$RUN_ID" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_-' '-')}"
mkdir -p "${ARTIFACT_ROOT:-./artifacts}"
log="$(mktemp "${TMPDIR:-/tmp}/furcast-run.XXXXXX")"
save_evidence() {
  result=$?
  run_dir="${ARTIFACT_ROOT:-./artifacts}/$RUN_ID"
  mkdir -p "$run_dir"
  cp "$log" "$run_dir/build.log"
  docker compose logs --no-color > "$run_dir/containers.log" 2>&1 || true
  docker compose ps -a > "$run_dir/container-status.txt" 2>&1 || true
  rm -f "$log"
  echo "Run: $RUN_ID; project: $COMPOSE_PROJECT_NAME; exit: $result; evidence: $run_dir"
}
trap save_evidence EXIT
docker compose config --quiet
docker compose build preprocessing 2>&1 | tee "$log"
docker compose up -d --force-recreate preprocessing oxford stanford adoption austin-legacy austin-current
failed=0
for service in preprocessing oxford stanford adoption austin-legacy austin-current; do
  cid="$(docker compose ps -aq "$service")"
  if [[ -z "$cid" ]]; then
    echo "Missing container: $service" >&2
    failed=1
    continue
  fi
  code="$(docker wait "$cid")"
  if [[ "$code" != 0 ]]; then
    echo "$service failed: $code" >&2
    failed=1
  fi
done
exit "$failed"
