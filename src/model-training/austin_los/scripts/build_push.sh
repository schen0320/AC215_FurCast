#!/usr/bin/env bash
# Build the austin_los training image for linux/amd64 and push it to Artifact Registry.
# Image tag = short git sha; GIT_SHA build arg = full sha. Prints ONLY the image URI on stdout:
#   IMG=$(bash scripts/build_push.sh)
set -euo pipefail

REPO_ROOT="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
cd "$REPO_ROOT"
set -a; source config/gcp.env; set +a

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "WARNING: uncommitted changes in the working tree; image tag $(git rev-parse --short HEAD) will not match the code inside." >&2
  git status --short --untracked-files=no >&2
fi

TAG=$(git rev-parse --short HEAD)
IMG=$AR_REPO/austin-los-train:$TAG
docker buildx build --platform linux/amd64 -f src/model-training/austin_los/Dockerfile \
  --build-arg GIT_SHA="$(git rev-parse HEAD)" -t "$IMG" --push . >&2
echo "$IMG"
