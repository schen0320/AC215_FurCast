#!/usr/bin/env bash
# Publish the DVC-tracked Austin current competing-risks arrays to a readable, versioned GCS prefix.
#
#   scripts/publish_processed.sh <DATA_VERSION>
#
# 1. dvc pull results/austin_los/austin_current_competing.dvc (and require a clean dvc status)
# 2. refuse if gs://.../current_competing/<DATA_VERSION>/ already exists (never overwrite)
# 3. upload every file plus manifest.json {data_version, git_commit, dvc md5, per-file md5/size}
set -euo pipefail

VERSION="${1:?usage: $0 <DATA_VERSION>}"
if [[ ! "$VERSION" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "DATA_VERSION must match [A-Za-z0-9._-]+" >&2; exit 2
fi

PKG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(git -C "$PKG_DIR" rev-parse --show-toplevel)"
set -a; source "$REPO_ROOT/config/gcp.env"; set +a

DVC_FILE="results/austin_los/austin_current_competing.dvc"
LOCAL_DIR="$REPO_ROOT/results/austin_los/austin_current_competing"
DEST="${DATA_BUCKET%/}/processed/austin_los/current_competing/${VERSION}"

cd "$REPO_ROOT"
if gsutil ls "$DEST/" >/dev/null 2>&1; then
  echo "ERROR: $DEST already exists; refusing to overwrite. Pick a new DATA_VERSION." >&2
  exit 1
fi

echo "[publish] dvc pull $DVC_FILE"
uv run --project "$PKG_DIR" dvc pull "$DVC_FILE"
STATUS="$(uv run --project "$PKG_DIR" dvc status "$DVC_FILE")"
if ! grep -q "up to date" <<<"$STATUS"; then
  echo "ERROR: local data differs from $DVC_FILE:" >&2; echo "$STATUS" >&2; exit 1
fi
if ! git diff --quiet HEAD -- "$DVC_FILE"; then
  echo "ERROR: $DVC_FILE has uncommitted changes; commit it first so git_commit identifies the data." >&2
  exit 1
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
MANIFEST="$STAGE/manifest.json"
# Validation/test episode IDs only (no features, no labels), recorded in the manifest as split_ids.
uv run --project "$PKG_DIR" python "$PKG_DIR/scripts/export_split_ids.py" \
  --data-dir "$LOCAL_DIR" --version "$VERSION" --out "$STAGE/splits" >/dev/null
uv run --project "$PKG_DIR" python - "$VERSION" "$REPO_ROOT/$DVC_FILE" "$LOCAL_DIR" "$MANIFEST" "$DEST" "$STAGE/splits" <<'PY'
import hashlib, json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
import yaml

version, dvc_file, local_dir, out, dest, split_dir = sys.argv[1:]
local_dir = Path(local_dir)
out_spec = yaml.safe_load(Path(dvc_file).read_text())['outs'][0]
files = {}
for path in sorted(p for p in local_dir.iterdir() if p.is_file()):
    files[path.name] = {'md5': hashlib.md5(path.read_bytes()).hexdigest(), 'size': path.stat().st_size}
if len(files) != out_spec['nfiles']:
    sys.exit(f'expected {out_spec["nfiles"]} files from {dvc_file}, found {len(files)}')
cache = Path(dvc_file).parents[2] / '.dvc' / 'cache' / 'files' / 'md5' / out_spec['md5'][:2] / out_spec['md5'][2:]
if cache.exists():
    expected = {e['relpath']: e['md5'] for e in json.loads(cache.read_text())}
    mismatch = {k for k in files if expected.get(k) != files[k]['md5']}
    if mismatch or set(expected) != set(files):
        sys.exit(f'files do not match DVC manifest: {sorted(mismatch or set(expected) ^ set(files))}')
manifest = {
    'data_version': version,
    'dataset': 'austin_los/current_competing',
    'uri': dest,
    'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
    'dvc_file': str(Path(dvc_file).relative_to(Path(dvc_file).parents[2])),
    'dvc_md5': out_spec['md5'],
    'dvc_size': out_spec['size'],
    'dvc_nfiles': out_spec['nfiles'],
    'published_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    'files': files,
    'split_ids': {f'splits/{p.name}': {'md5': hashlib.md5(p.read_bytes()).hexdigest(),
                                       'n': sum(1 for _ in p.open()) - 1}
                  for p in sorted(Path(split_dir).glob('*.csv'))},
}
Path(out).write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps({k: v for k, v in manifest.items() if k != 'files'}, indent=2))
PY

# Re-check right before writing to narrow the race window.
if gsutil ls "$DEST/" >/dev/null 2>&1; then
  echo "ERROR: $DEST appeared while preparing; refusing to overwrite." >&2; exit 1
fi
echo "[publish] uploading to $DEST/"
gsutil -m cp -n "$LOCAL_DIR"/* "$DEST/"
gsutil -m cp -n "$STAGE"/splits/*.csv "$DEST/splits/"
gsutil cp -n "$MANIFEST" "$DEST/manifest.json"
echo "[publish] done:"
gsutil ls -l "$DEST/"
