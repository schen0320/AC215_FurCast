#!/bin/bash
# Builds and pushes all five immutable images to an existing Artifact Registry.
set -euo pipefail
if [[ $# != 3 || ! "$1" =~ ^[a-z0-9-]+-docker\.pkg\.dev/[a-z0-9-]+/[a-z0-9-]+$ || ! "$2" =~ ^[a-z0-9][a-z0-9._-]{0,90}$ ]]; then
  echo "Usage: bash $0 REGISTRY/PROJECT/REPOSITORY RELEASE IMAGE_MANIFEST.json" >&2
  exit 2
fi
registry=$1
release=$2
manifest=$3
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
for role in gateway breed pawpularity adoption-speed austin; do
  image="$registry/inference-$role"
  docker buildx build --platform linux/amd64 --target "$role" \
    --file src/distributed-inference/Dockerfile --tag "$image:$release" \
    --metadata-file "$scratch/$role.json" --push .
done
python - "$scratch" "$registry" "$manifest" <<'PY'
import json
import sys
from pathlib import Path

scratch, registry, manifest = sys.argv[1:]
images = {
    meta.stem: f"{registry}/inference-{meta.stem}@{json.loads(meta.read_text())['containerimage.digest']}"
    for meta in sorted(Path(scratch).glob("*.json"))
}
Path(manifest).write_text(json.dumps(images, indent=2) + "\n")
PY
