#!/usr/bin/env bash
# Deploy the committed HEAD of this repo to the MS4 test VM and rebuild the frontend (and
# optionally the Firebase BFF). The five inference containers are left running.
#
# Usage:
#   scripts/deploy-vm-frontend.sh            # rebuild the frontend only
#   scripts/deploy-vm-frontend.sh --with-bff # also rebuild src/firebase-bff
#
# Only committed code is deployed (git archive HEAD). The code goes to ~/furcast-ms4-<commit> on
# the VM; after a healthy deploy, older ~/furcast-ms4-* directories are removed. The env file and
# model artifacts are reused from the existing deployment (ENV_DIR).
# Override any setting below with an environment variable, e.g. VM_ZONE=us-east1-b.
set -euo pipefail

VM_NAME="${VM_NAME:-furcast-ms4-test}"
VM_PROJECT="${VM_PROJECT:-ac215-508611}"
VM_ZONE="${VM_ZONE:-us-central1-a}"
# Existing deployment that holds .env.firebase and .furcast-serving
ENV_DIR="${ENV_DIR:-/home/wenhaohu/furcast-ms4-a4ecd96}"
COMPOSE_PROJECT="${COMPOSE_PROJECT:-furcast-distributed}"

services="frontend"
case "${1:-}" in
  "") ;;
  --with-bff) services="frontend firebase-bff" ;;
  -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
  *) echo "Unknown option: $1 (use --with-bff or --help)" >&2; exit 2 ;;
esac

cd "$(git rev-parse --show-toplevel)"
commit="$(git rev-parse --short HEAD)"

if ! git diff --quiet HEAD -- src/frontend-app src/firebase-bff; then
  echo "Note: uncommitted changes in src/frontend-app or src/firebase-bff are NOT deployed." >&2
fi
upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
if [[ -n "$upstream" ]] && [[ -n "$(git rev-list "$upstream"..HEAD)" ]]; then
  echo "Note: HEAD ($commit) has commits that are not pushed to $upstream yet." >&2
fi

archive="$(mktemp -d)/furcast-$commit.tgz"
trap 'rm -rf "$(dirname "$archive")"' EXIT
git archive --format=tar.gz -o "$archive" HEAD \
  compose.firebase.yaml compose.inference.yaml .dockerignore \
  src/frontend-app/my-app src/firebase-bff src/distributed-inference

gcloud_args=(--project="$VM_PROJECT" --zone="$VM_ZONE")
echo "Uploading $commit to $VM_NAME..."
gcloud compute scp "${gcloud_args[@]}" "$archive" "$VM_NAME:furcast-$commit.tgz"

echo "Rebuilding: $services"
gcloud compute ssh "$VM_NAME" "${gcloud_args[@]}" --command="
set -euo pipefail
D=\$HOME/furcast-ms4-$commit
rm -rf \"\$D\" && mkdir -p \"\$D\"
tar -xzf \$HOME/furcast-$commit.tgz -C \"\$D\" && rm \$HOME/furcast-$commit.tgz
echo $commit > \"\$D/deployed-source-commit\"
cd \"\$D\"
sudo env FURCAST_ARTIFACTS='$ENV_DIR/.furcast-serving' docker compose -p '$COMPOSE_PROJECT' \
  --project-directory \"\$D\" --env-file '$ENV_DIR/.env.firebase' \
  -f compose.inference.yaml -f compose.firebase.yaml \
  up --build -d --no-deps $services
for i in \$(seq 1 30); do
  curl -fsS -o /dev/null http://127.0.0.1:3000/ && curl -fsS -o /dev/null http://127.0.0.1:3000/api/v1/health && break
  sleep 2
done
curl -fsS -o /dev/null -w 'frontend: HTTP %{http_code}\n' http://127.0.0.1:3000/
curl -fsS http://127.0.0.1:3000/api/v1/health && echo
echo \"Deployed $commit from \$D\"
# Reached only when the checks above pass (set -e). Running containers do not need their source
# directory, so older deploy directories in this user's home can go.
for old in \$HOME/furcast-ms4-*; do
  if [ -d \"\$old\" ] && [ \"\$old\" != \"\$D\" ]; then rm -rf \"\$old\" && echo \"Removed old deploy \$old\"; fi
done
"

echo "Done. Open http://localhost:3000 through the SSH tunnel and hard-refresh (Cmd+Shift+R)."
