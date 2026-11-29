#!/bin/bash
# Publishes the exact staged files and keeps each release immutable.
set -euo pipefail
if [[ $# != 3 || ! "$2" =~ ^[a-z0-9_.-]+$ || ! "$3" =~ ^[a-z0-9][a-z0-9._-]{0,90}$ ]]; then
  echo "Usage: bash $0 STAGED_DIR GCS_BUCKET RELEASE" >&2
  exit 2
fi
stage=$1
destination="gs://$2/distributed/$3"
# Validate all staged files against the manifest before any uploads.
manifest=$(python - "$stage" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

stage = Path(sys.argv[1])
sys.path.insert(0, "src/distributed-inference")
from furcast_serving.artifacts import MODEL_FILES

manifest = json.loads((stage / "sha256.json").read_text())
if set(manifest) != set(MODEL_FILES):
    raise ValueError("Invalid release manifest")
for service, filenames in MODEL_FILES.items():
    if set(manifest[service]) != set(filenames):
        raise ValueError("Unexpected files in manifest")
    for filename in filenames:
        entry = f"{service}/{filename}"
        with (stage / entry).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != manifest[service][filename]:
                raise ValueError(f"Invalid checksum for {entry}")
        print(entry)
PY
)
publish() {
  local entry=$1 source target actual expected
  source="$stage/$entry"
  target="$destination/$entry"
  if gcloud storage cp --if-generation-match=0 "$source" "$target"; then return; fi
  expected=$(sha256sum < "$source")
  actual=$(gcloud storage cat "$target" | sha256sum)
  if [[ "$actual" != "$expected" ]]; then
    echo "Existing object does not match this release: $target" >&2
    return 1
  fi
}

while IFS= read -r entry; do
  publish "$entry"
done <<< "$manifest"
publish sha256.json
