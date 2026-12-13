#!/usr/bin/env bash
# Uploads six images only after publishing approval. Model objects must already exist.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ $# != 3 || ! "$1" =~ ^[a-f0-9]{40}$ ]]; then
  echo "Usage: bash scripts/gke/release-images.sh GIT_SHA MODEL_RELEASE.json OUTPUT.json" >&2
  exit 2
fi
if [[ "${FURCAST_APPROVE_PUBLISH:-}" != "furcast-demo" ]]; then
  echo "Image uploads require separate approval: FURCAST_APPROVE_PUBLISH=furcast-demo" >&2
  exit 2
fi
: "${VITE_FIREBASE_API_KEY:?Set the public Firebase Web API key}"
: "${VITE_FIREBASE_APP_ID:?Set the public Firebase Web app ID}"
release=$1
models=$2
output=$3
if [[ -e "$output" ]]; then
  echo "Choose a new output path; existing release manifests are kept for rollback." >&2
  exit 2
fi
registry=us-central1-docker.pkg.dev/ac215-508611/furcast215
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
# Keep the verified model manifest and emitted release tied to the same inputs.
cp -- "$models" "$scratch/models.json"
models="$scratch/models.json"
python3 scripts/gke/verify_model_release.py "$models"
bash infrastructure/gcp/release-images.sh "$registry" "$release" "$scratch/inference.json"
docker buildx build --platform linux/amd64 --push \
  -t "$registry/firebase-bff:$release" --metadata-file "$scratch/firebase-bff.json" \
  src/firebase-bff
docker buildx build --platform linux/amd64 --push \
  -t "$registry/frontend:$release" --metadata-file "$scratch/frontend.json" \
  --build-arg VITE_USE_MOCK=false --build-arg VITE_API_BASE_URL=/api/v1 \
  --build-arg VITE_FIREBASE_PROJECT_ID=furcast-3ccfe \
  --build-arg VITE_FIREBASE_AUTH_DOMAIN=furcast-3ccfe.firebaseapp.com \
  --build-arg VITE_FIREBASE_API_KEY --build-arg VITE_FIREBASE_APP_ID \
  src/frontend-app/my-app
python3 - "$scratch" "$registry" "$release" "$models" "$output" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, 'scripts/gke')
from render_release import validate
scratch, registry, version, models, output = sys.argv[1:]
scratch = Path(scratch)
images = json.loads((scratch/'inference.json').read_text())
for role in ('frontend', 'firebase-bff'):
    digest = json.loads((scratch/(role+'.json')).read_text())['containerimage.digest']
    images[role] = f'{registry}/{role}@{digest}'
release = dict(schema_version=1, release=version, images=images, **json.loads(Path(models).read_text()))
validate(release)
with Path(output).open('x') as stream:
    stream.write(json.dumps(release, indent=2)+'\n')
PY
