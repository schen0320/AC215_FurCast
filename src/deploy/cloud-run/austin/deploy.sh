#!/usr/bin/env bash
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$here/../../../.."

# Read the team's checked-in, non-secret project settings.
source config/gcp.env
project=${FURCAST_PROJECT:-$PROJECT_ID}
region=${FURCAST_REGION:-$REGION}
registry=${FURCAST_AR_REPO:-$AR_REPO}
runtime_account=${FURCAST_RUNTIME_ACCOUNT:-$SERVICE_ACCOUNT}
remote=${AUSTIN_DVC_REMOTE:-${DATA_BUCKET%/}/austin-los}
adoption_uri=${AUSTIN_ADOPTION_MODEL_URI:-${DATA_BUCKET%/}/models/austin_los/lgbm/dgc7360k}
service=furcast-austin-los

case "${1:-}" in
  ''|--update) ;;
  *) echo 'Usage: bash src/deploy/cloud-run/austin/deploy.sh [--update]' >&2; exit 2 ;;
esac
if [[ ! -f src/model-training/austin_los/uv.lock || ! -f results/austin_los/product_v1.dvc || ! -f results/austin_los/austin_current_competing.dvc ]]; then
  echo 'Run with the FurCast source tree, Austin lockfile, and both Austin DVC pointers.' >&2
  exit 2
fi
repository=${FURCAST_REPOSITORY:-${registry##*/}}
if [[ -n "${FURCAST_REPOSITORY:-}" ]]; then
  registry="$region-docker.pkg.dev/$project/$repository"
fi
if [[ -z "$repository" || "$registry" != "$region-docker.pkg.dev/$project/$repository" ]]; then
  echo 'The Artifact Registry path must match the deployment project and region.' >&2
  exit 2
fi

existing=$(gcloud run services list --project "$project" --region "$region" \
  --filter="metadata.name=$service" --format='value(metadata.name)')
if [[ -n "$existing" && "${1:-}" != --update ]]; then
  echo "$service already exists in $project/$region. Use --update for an intended redeployment." >&2
  exit 2
fi
gcloud artifacts repositories describe "$repository" --project "$project" --location "$region" >/dev/null

image_base="$registry/$service"
image=${FURCAST_IMAGE:-}
if [[ -n "$image" ]]; then
  digest=${image#"$image_base@"}
else
  image="$image_base:$(date -u +%Y%m%d-%H%M%S)-$$"
  gcloud builds submit . --project "$project" --region "$region" \
    --config "$here/cloudbuild.yaml" --ignore-file "$here/Dockerfile.dockerignore" \
    --substitutions "_IMAGE=$image"
  digest=$(gcloud artifacts docker images describe "$image" --project "$project" \
    --format='value(image_summary.digest)')
fi
if [[ ! "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]; then
  echo "Expected a digest for $image_base; received $image" >&2
  exit 1
fi

rollout=()
if [[ -n "${FURCAST_DEPLOY_TAG:-}" ]]; then
  rollout=(--no-traffic --tag "$FURCAST_DEPLOY_TAG")
fi
access=()
if [[ -z "$existing" ]]; then
  access=(--invoker-iam-check --no-allow-unauthenticated)
fi
labels=component=austin-los
if [[ -n "${FURCAST_SOURCE_REVISION:-}" ]]; then
  labels+=",source-revision=$FURCAST_SOURCE_REVISION"
fi
gcloud run deploy "$service" --project "$project" --region "$region" --quiet \
  --image "$image_base@$digest" --service-account "$runtime_account" \
  "${access[@]}" \
  --update-env-vars "AUSTIN_DVC_REMOTE=$remote,AUSTIN_ADOPTION_MODEL_URI=$adoption_uri" \
  --port 8080 --cpu 1 --memory 1Gi --cpu-throttling --concurrency 1 --timeout 60s \
  --no-cpu-boost --min-instances 0 --max-instances 2 \
  --update-labels "$labels" "${rollout[@]}" \
  --startup-probe 'httpGet.path=/health,httpGet.port=8080,periodSeconds=10,timeoutSeconds=2,failureThreshold=18'

gcloud run services describe "$service" --project "$project" --region "$region" \
  --format='yaml(status.url,status.latestReadyRevisionName)'
