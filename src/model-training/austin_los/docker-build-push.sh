#!/usr/bin/env bash
[ -n "${BASH_VERSION:-}" ] || exec bash "$0" "$@"
set -euo pipefail
COMPONENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$COMPONENT_DIR/../../.." && pwd)"
set -a
source "${GCP_ENV_FILE:-$ROOT/config/gcp.env}"
set +a
REVISION="$(git -C "$ROOT" rev-parse HEAD)"
if [[ -n "$(git -C "$ROOT" status --porcelain)" ]]; then REVISION="$REVISION-dirty"; fi
IMAGE="$AR_REPO/austin-training:v2"
docker buildx build --platform linux/amd64 --build-arg "GIT_SHA=$REVISION" -f "$COMPONENT_DIR/Dockerfile.controller" -t "$IMAGE" --push "$ROOT"
printf '%s\n' "Published $IMAGE"
IMAGE="$AR_REPO/austin-trainer-runtime:v2"
docker buildx build --platform linux/amd64 --build-arg "GIT_SHA=$REVISION" -f "$COMPONENT_DIR/Dockerfile.runtime" -t "$IMAGE" --push "$ROOT"
printf '%s\n' "Published $IMAGE"
