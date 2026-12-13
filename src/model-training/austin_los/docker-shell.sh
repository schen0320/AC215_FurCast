#!/usr/bin/env bash
[ -n "${BASH_VERSION:-}" ] || exec bash "$0" "$@"
set -euo pipefail
COMPONENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$COMPONENT_DIR/../../.." && pwd)"
set -a
source "${GCP_ENV_FILE:-$ROOT/config/gcp.env}"
set +a
IMAGE="furcast-austin-training:v2"
REVISION="$(git -C "$ROOT" rev-parse HEAD)"
if [[ -n "$(git -C "$ROOT" status --porcelain)" ]]; then REVISION="$REVISION-dirty"; fi
docker build --platform linux/amd64 --build-arg "GIT_SHA=$REVISION" -f "$COMPONENT_DIR/Dockerfile.controller" -t "$IMAGE" "$ROOT" >&2
ARGS=(--rm -i --platform linux/amd64 --mount "type=volume,source=furcast-austin-v2,target=/workspace")
[[ -t 0 && -t 1 ]] && ARGS+=(-t)
ADC="${GOOGLE_APPLICATION_CREDENTIALS:-${CLOUDSDK_CONFIG:-$HOME/.config/gcloud}/application_default_credentials.json}"
if [[ -f "$ADC" ]]; then
  ARGS+=(--mount "type=bind,source=$ADC,target=/credentials/adc.json,readonly" --env GOOGLE_APPLICATION_CREDENTIALS=/credentials/adc.json)
fi
for KEY in PROJECT_ID REGION DATA_BUCKET AR_REPO SERVICE_ACCOUNT WANDB_ENTITY WANDB_PROJECT WANDB_SECRET_NAME AUSTIN_RAW_URI AUSTIN_CURRENT_DATA_URI AUSTIN_COMBINED_DATA_URI; do
  if [[ -n "${!KEY:-}" ]]; then export "$KEY"; ARGS+=(--env "$KEY"); fi
done
exec docker run "${ARGS[@]}" "$IMAGE" "$@"
