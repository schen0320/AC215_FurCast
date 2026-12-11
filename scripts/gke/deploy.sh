#!/usr/bin/env bash
# Apply an already reviewed release. Does not create a cluster, IAM, or a secret.
set -euo pipefail
if [[ $# != 1 || ! -f "$1/release.json" ]]; then
  echo "Usage: bash scripts/gke/deploy.sh RENDERED_RELEASE_DIRECTORY" >&2
  exit 2
fi
if [[ "${FURCAST_APPROVE_DEPLOY:-}" != "furcast-demo" ]]; then
  echo "Cloud deployment requires separate approval; set FURCAST_APPROVE_DEPLOY=furcast-demo afterwards." >&2
  exit 2
fi
context=gke_ac215-508611_us-central1_furcast-demo
k=(kubectl --context="$context" -n furcast)
# Bootstrap namespace and Secret are operator-owned, outside the CD identity's privileges.
"${k[@]}" get secret furcast-media -o name >/dev/null
manifest=$(mktemp)
trap 'rm -f "$manifest"' EXIT
"${k[@]}" kustomize "$1" > "$manifest"
# Namespace is created during bootstrap, not by the namespace-scoped CD principal.
"${FURCAST_DEPLOY_PYTHON:-python3}" "$(dirname "$0")/validate_manifest.py" "$manifest"
"${k[@]}" apply --dry-run=server -f "$manifest" >/dev/null
"${k[@]}" apply -f "$manifest"
for service in breed pawpularity austin gateway firebase-bff frontend; do
  "${k[@]}" rollout status "deployment/$service" --timeout=600s
done
"${k[@]}" wait gateway/furcast --for=condition=Programmed --timeout=600s
echo "Rollouts complete. Run verify.sh and authenticated browser smoke before declaring success."
