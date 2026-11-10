#!/usr/bin/env bash
# Current keeps its original one-argument interface. Combined publication requires
# explicit sources and a confirmed audit; --dry-run is local-only and exits 2.
set -euo pipefail
usage() {
  echo "usage: $0 <DATA_VERSION> [--dataset current_competing|combined_competing] [--source-dir DIR] [--dvc-file FILE] [--provenance-dir DIR --provenance-dvc-file FILE] [--dry-run]"
}
VERSION=""; DATASET="current_competing"; SOURCE_ARG=""; DVC_ARG=""; DRY_RUN=0
PROVENANCE_ARG=""; PROVENANCE_DVC_ARG=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dataset|--source-dir|--dvc-file|--provenance-dir|--provenance-dvc-file)
      [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || { usage >&2; exit 2; }
      case "$1" in
        --dataset) DATASET="$2" ;;
        --source-dir) SOURCE_ARG="$2" ;;
        --dvc-file) DVC_ARG="$2" ;;
        --provenance-dir) PROVENANCE_ARG="$2" ;;
        --provenance-dvc-file) PROVENANCE_DVC_ARG="$2" ;;
      esac
      shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    --*) usage >&2; exit 2 ;;
    *) [[ -z "$VERSION" ]] || { usage >&2; exit 2; }; VERSION="$1"; shift ;;
  esac
done
if [[ -z "$VERSION" || ! "$VERSION" =~ ^[A-Za-z0-9._-]+$ || "$VERSION" == . || "$VERSION" == .. ]]; then
  echo "DATA_VERSION must be a non-dot version matching [A-Za-z0-9._-]+" >&2; exit 2
fi
case "$DATASET" in current_competing|combined_competing) ;; *) usage >&2; exit 2 ;; esac
PKG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(git -C "$PKG_DIR" rev-parse --show-toplevel)"
set -a; source "$REPO_ROOT/config/gcp.env"; set +a
cd "$REPO_ROOT"
publish_python() {
  if [[ -n "${PUBLISH_PYTHON:-}" ]]; then "$PUBLISH_PYTHON" "$@"; else uv run --project "$PKG_DIR" python "$@"; fi
}
publish_dvc() {
  if [[ -n "${PUBLISH_DVC:-}" ]]; then "$PUBLISH_DVC" "$@"; else uv run --project "$PKG_DIR" dvc "$@"; fi
}
if [[ "$DATASET" == combined_competing ]]; then
  [[ "$VERSION" == v1 ]] || { echo "Combined currently targets the approved spec version v1 only" >&2; exit 2; }
  [[ -n "$SOURCE_ARG" ]] || { echo "Combined requires --source-dir" >&2; exit 2; }
  [[ "$DRY_RUN" == 1 || -n "$DVC_ARG" ]] || { echo "Combined publication requires --dvc-file" >&2; exit 2; }
  [[ "${DATA_BUCKET%/}" == gs://ac215-furcast ]] || { echo "Combined bucket must be gs://ac215-furcast" >&2; exit 2; }
fi
LOCAL_DIR="${SOURCE_ARG:-results/austin_los/austin_current_competing}"
[[ "$LOCAL_DIR" == /* ]] || LOCAL_DIR="$REPO_ROOT/$LOCAL_DIR"
DVC_FILE="$DVC_ARG"
if [[ -z "$DVC_FILE" && "$DATASET" == current_competing && -z "$SOURCE_ARG" ]]; then
  DVC_FILE="results/austin_los/austin_current_competing.dvc"
fi
if [[ "$DRY_RUN" == 0 && -z "$DVC_FILE" ]]; then
  echo "An explicit --source-dir requires --dvc-file for publication" >&2; exit 2
fi
DVC_PATH="$DVC_FILE"
[[ -z "$DVC_PATH" || "$DVC_PATH" == /* ]] || DVC_PATH="$REPO_ROOT/$DVC_PATH"
DEST="${DATA_BUCKET%/}/processed/austin_los/${DATASET}/${VERSION}"
PROVENANCE_DIR="$PROVENANCE_ARG"; PROVENANCE_DVC_PATH="$PROVENANCE_DVC_ARG"
[[ -z "$PROVENANCE_DIR" || "$PROVENANCE_DIR" == /* ]] || PROVENANCE_DIR="$REPO_ROOT/$PROVENANCE_DIR"
[[ -z "$PROVENANCE_DVC_PATH" || "$PROVENANCE_DVC_PATH" == /* ]] || PROVENANCE_DVC_PATH="$REPO_ROOT/$PROVENANCE_DVC_PATH"
if [[ -n "$PROVENANCE_ARG" || -n "$PROVENANCE_DVC_ARG" ]]; then
  [[ "$DATASET" == combined_competing && -n "$PROVENANCE_ARG" && -n "$PROVENANCE_DVC_ARG" ]] || { echo "Provenance needs both arguments and combined_competing" >&2; exit 2; }
fi

# Refuse an unconfirmed combined release before any cloud request or DVC mutation.
if [[ "$DATASET" == combined_competing && "$DRY_RUN" == 0 ]]; then
  publish_python - "$LOCAL_DIR/audit.json" "$PROVENANCE_DIR" "$PROVENANCE_DVC_PATH" <<'GATE'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
if p.is_symlink() or not p.is_file():
    sys.exit('Combined publication requires a regular audit.json')
audit = json.loads(p.read_text())
d = audit.get('decision_confirmation')
if audit.get('release_ready') is not True or not isinstance(d, dict) or d.get('confirmed') is not True or not isinstance(d.get('reference'), str) or not d['reference'].strip():
    sys.exit('Combined release is pending: release_ready and confirmed decision reference are required')
if audit.get('require_provenance_for_release') and not all(sys.argv[2:4]):
    sys.exit('This formal combined release requires provenance directory and DVC pointer')
GATE
fi

# A failed permission/network lookup is not proof that the target is absent.
assert_destination_absent() {
  if [[ -n "${PUBLISH_STORAGE_PYTHON:-}" ]]; then
    "$PUBLISH_STORAGE_PYTHON" "$PKG_DIR/scripts/publish_storage.py" absent "$DEST"
    return
  fi
  local listing
  if listing="$(gsutil ls "$DEST/" 2>&1)"; then
    echo "ERROR: $DEST already exists; refusing to overwrite." >&2; exit 1
  elif [[ "$listing" != *"matched no objects"* && "$listing" != *"matched no URLs"* ]]; then
    echo "ERROR: cannot verify destination absence; no upload attempted: $listing" >&2; exit 1
  fi
}
if [[ "$DRY_RUN" == 0 ]]; then
  assert_destination_absent
  if [[ "$DATASET" == current_competing ]]; then
    echo "[publish] dvc pull $DVC_FILE"
    publish_dvc pull "$DVC_FILE"
  fi
  STATUS="$(publish_dvc status "$DVC_FILE")"
  if ! grep -q "up to date" <<<"$STATUS"; then
    echo "ERROR: local data differs from $DVC_FILE: $STATUS" >&2; exit 1
  fi
  git ls-files --error-unmatch -- "$DVC_FILE" >/dev/null
  if ! git diff --quiet HEAD -- "$DVC_FILE"; then
    echo "ERROR: commit the DVC pointer before publication." >&2; exit 1
  fi
  if [[ -n "$PROVENANCE_DVC_ARG" ]]; then
    STATUS="$(publish_dvc status "$PROVENANCE_DVC_ARG")"
    [[ "$STATUS" == *"up to date"* ]] || { echo "Provenance differs from DVC pointer: $STATUS" >&2; exit 1; }
    git ls-files --error-unmatch -- "$PROVENANCE_DVC_ARG" >/dev/null
    git diff --quiet HEAD -- "$PROVENANCE_DVC_ARG" || { echo "Commit the provenance DVC pointer before publication" >&2; exit 1; }
  fi
fi
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
MANIFEST="$STAGE/manifest.json"
publish_python "$PKG_DIR/scripts/export_split_ids.py" \
  --data-dir "$LOCAL_DIR" --version "$VERSION" --out "$STAGE/splits" >/dev/null
publish_python - "$VERSION" "$DVC_PATH" "$LOCAL_DIR" "$MANIFEST" "$DEST" "$STAGE/splits" "$DATASET" "$DRY_RUN" "$REPO_ROOT" "$PKG_DIR" "$PROVENANCE_DIR" "$PROVENANCE_DVC_PATH" <<'MANIFEST_PY'
import hashlib, json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import sparse
import yaml
version, dvc_file, local_dir, out, dest, split_dir, dataset, dry_run, repo, package, provenance_dir, provenance_dvc = sys.argv[1:]
local_dir, repo, package = Path(local_dir), Path(repo), Path(package)
dry_run = dry_run == '1'
core = {'intake_features.csv', 'labels_and_splits.csv', 'feature_names.json', 'train_fitted_preprocessor.joblib', 'audit.json',
        *[f'{prefix}_{split}.{ext}' for split in ('train', 'validation', 'test') for prefix, ext in [('X', 'npz'), ('labels', 'csv')]]}
if local_dir.is_symlink() or not local_dir.is_dir() or {p.name for p in local_dir.iterdir()} != core:
    sys.exit('Expected exactly the 11 core C files, without extra entries')
if any(p.is_symlink() or not p.is_file() for p in local_dir.iterdir()):
    sys.exit('C members must be regular files')
files = {p.name: {'md5': hashlib.md5(p.read_bytes()).hexdigest(), 'size': p.stat().st_size}
         for p in sorted(local_dir.iterdir())}
names = json.loads((local_dir / 'feature_names.json').read_text())
if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names) or len(set(names)) != len(names):
    sys.exit('feature_names must be a nonempty unique string list')
for split in ('train', 'validation', 'test'):
    matrix = sparse.load_npz(local_dir / f'X_{split}.npz')
    labels = pd.read_csv(local_dir / f'labels_{split}.csv', usecols=['episode_id'])
    if matrix.shape != (len(labels), len(names)) or not np.isfinite(matrix.data).all():
        sys.exit(f'{split}: matrix shape/finite values differ from labels and feature_names')
pending = []
if dataset == 'combined_competing':
    audit = json.loads((local_dir / 'audit.json').read_text())
    decision = audit.get('decision_confirmation')
    if audit.get('release_ready') is not True:
        pending.append('audit.release_ready is not true')
    if not isinstance(decision, dict) or decision.get('confirmed') is not True or not isinstance(decision.get('reference'), str) or not decision['reference'].strip():
        pending.append('Muxin decision_confirmation.confirmed/reference is missing')
    if len(names) != 86 and (not isinstance(decision, dict) or decision.get('feature_dimension') != len(names)):
        pending.append('Changed feature dimension needs decision_confirmation.feature_dimension acknowledgement')
    for short in ('val', 'test'):
        produced = Path(split_dir) / f'{short}_ids_{version}.csv'
        frozen = package / 'splits' / f'{short}_ids_v1.csv'
        if not frozen.is_file() or frozen.is_symlink() or produced.read_bytes() != frozen.read_bytes():
            sys.exit(f'{short}: episode-ID bytes/order differ from frozen v1 Git list')
if pending and not dry_run:
    sys.exit('Combined publication blocked: ' + '; '.join(pending))
if dvc_file:
    pointer = Path(dvc_file)
    if pointer.is_symlink() or not pointer.is_file():
        sys.exit('DVC pointer must be a regular file')
    try:
        pointer_rel = pointer.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        sys.exit('DVC pointer must be inside the checkout')
    (out_spec,) = yaml.safe_load(pointer.read_text())['outs']
    if (pointer.parent / out_spec['path']).resolve() != local_dir.resolve():
        sys.exit('DVC pointer does not address --source-dir')
    if out_spec['nfiles'] != len(files) or out_spec['size'] != sum(f['size'] for f in files.values()):
        sys.exit('DVC pointer file count/bytes differ')
    cache = repo / '.dvc/cache/files/md5' / out_spec['md5'][:2] / out_spec['md5'][2:]
    if cache.exists():
        expected = {e['relpath']: e['md5'] for e in json.loads(cache.read_text())}
        if expected != {k: v['md5'] for k, v in files.items()}:
            sys.exit('Files do not match DVC directory manifest')
else:
    pointer_rel, out_spec = None, {'md5': None, 'size': sum(f['size'] for f in files.values()), 'nfiles': len(files)}
    pending.append('No DVC pointer supplied; publication requires a committed pointer')
if dry_run:
    pending.append('Dry-run skips remote existence and DVC pull/status/commit checks; nothing uploaded')
manifest = {'data_version': version, 'dataset': 'austin_los/' + dataset, 'uri': dest,
    'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
    'dvc_file': pointer_rel, 'dvc_md5': out_spec['md5'], 'dvc_size': out_spec['size'], 'dvc_nfiles': out_spec['nfiles'],
    'files': files, 'split_ids': {f'splits/{p.name}': {'md5': hashlib.md5(p.read_bytes()).hexdigest(),
        'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'size': p.stat().st_size,
        'n': sum(1 for _ in p.open()) - 1}
                                for p in sorted(Path(split_dir).glob('*.csv'))},
    'feature_names_sha256': hashlib.sha256((local_dir / 'feature_names.json').read_bytes()).hexdigest(),
    'dry_run': dry_run, 'pending': pending}
if provenance_dir:
    root, pointer = Path(provenance_dir), Path(provenance_dvc)
    if root.is_symlink() or not root.is_dir() or any(p.is_symlink() or not p.is_file() for p in root.iterdir()):
        sys.exit('Provenance must contain flat regular files')
    if pointer.is_symlink() or not pointer.is_file():
        sys.exit('Provenance DVC pointer must be a regular file')
    (spec,) = yaml.safe_load(pointer.read_text())['outs']
    if (pointer.parent / spec['path']).resolve() != root.resolve():
        sys.exit('Provenance pointer does not address selected directory')
    entries = {p.name: {'md5': hashlib.md5(p.read_bytes()).hexdigest(),
        'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'size': p.stat().st_size}
        for p in sorted(root.iterdir())}
    if not entries or spec['nfiles'] != len(entries) or spec['size'] != sum(e['size'] for e in entries.values()):
        sys.exit('Provenance count/size differs from DVC pointer')
    manifest['provenance'] = {'prefix': 'provenance/', 'dvc_file': pointer.resolve().relative_to(repo.resolve()).as_posix(),
        'dvc_md5': spec['md5'], 'dvc_size': spec['size'], 'dvc_nfiles': spec['nfiles'], 'files': entries}
manifest['files'] = {k: {**v, 'sha256': hashlib.sha256((local_dir/k).read_bytes()).hexdigest()} for k,v in files.items()}
if dry_run:
    manifest['upload_performed'] = False
manifest['prepared_at' if dry_run else 'published_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
Path(out).write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest if dry_run else {k: v for k, v in manifest.items() if k != 'files'}, indent=2))
MANIFEST_PY
if [[ "$DRY_RUN" == 1 ]]; then
  echo "[preflight] no pull/upload performed; manifest is a plan, not a publication receipt." >&2
  exit 2
fi
assert_destination_absent
echo "[publish] uploading to $DEST/"
if [[ -n "${PUBLISH_STORAGE_PYTHON:-}" ]]; then
  "$PUBLISH_STORAGE_PYTHON" "$PKG_DIR/scripts/publish_storage.py" upload "$DEST" "$LOCAL_DIR" "$STAGE" "$PROVENANCE_DIR"
  exit 0
fi
gsutil -m cp -n "$LOCAL_DIR"/* "$DEST/"
gsutil -m cp -n "$STAGE"/splits/*.csv "$DEST/splits/"
if [[ -n "$PROVENANCE_DIR" ]]; then gsutil -m cp -n "$PROVENANCE_DIR"/* "$DEST/provenance/"; fi
gsutil cp -n "$MANIFEST" "$DEST/manifest.json"
echo "[publish] done:"
gsutil ls -l "$DEST/"
