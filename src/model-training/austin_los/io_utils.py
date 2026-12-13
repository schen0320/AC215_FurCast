"""Uniform local / gs:// IO for training: tables, directory materialization, upload, fingerprints.

Paths that do not start with gs:// keep the historical behaviour: absolute paths are used as-is and relative
paths are resolved against the current directory first, then against FURCAST_ROOT (the project root).
"""
import base64
import fnmatch
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import pandas as pd

GCS_PREFIX = 'gs://'


def is_gcs(uri) -> bool:
    return str(uri).startswith(GCS_PREFIX)


def _fs():
    import gcsfs  # imported lazily so offline/local runs never touch GCS libraries
    return gcsfs.GCSFileSystem()


def resolve_local(path) -> Path:
    """Resolve a non-gs:// path; relative paths fall back to FURCAST_ROOT like los_cox.paths.load_config."""
    from los_cox_data.paths import ROOT
    path = Path(path).expanduser()
    if path.is_absolute() or path.exists():
        return path.resolve()
    return (ROOT / path).resolve()


def read_table(uri) -> pd.DataFrame:
    """Read a .parquet or .csv table from a local path or gs:// URI."""
    uri = str(uri)
    suffix = Path(uri.split('?')[0]).suffix.lower()
    if suffix not in ('.parquet', '.csv'):
        raise ValueError(f'read_table supports .parquet and .csv, got {uri}')
    if is_gcs(uri):
        with _fs().open(uri, 'rb') as stream:
            return pd.read_parquet(stream) if suffix == '.parquet' else pd.read_csv(stream)
    path = resolve_local(uri)
    return pd.read_parquet(path) if suffix == '.parquet' else pd.read_csv(path)


def read_json(uri):
    if is_gcs(uri):
        with _fs().open(str(uri), 'r') as stream:
            return json.load(stream)
    return json.loads(resolve_local(uri).read_text())


def exists(uri) -> bool:
    return _fs().exists(str(uri)) if is_gcs(uri) else resolve_local(uri).exists()


def materialize(uri, exclude=(), log=print) -> Path:
    """Return a local directory holding the files of `uri`.

    gs:// directories are downloaded (top level only) into a fresh temporary directory, skipping basenames that
    match any glob in `exclude`; local directories are returned unchanged (excludes are enforced by the reader).
    """
    if str(uri).endswith('.zip'):
        from common.austin_artifacts import extract_zip
        local = Path(tempfile.mkdtemp(prefix='austin_clean_'))
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)/'clean.zip'
            if is_gcs(uri):
                _fs().get(str(uri), str(archive))
            else:
                shutil.copyfile(resolve_local(uri), archive)
            extract_zip(archive, local, exclude=exclude)
        return local
    if not is_gcs(uri):
        return resolve_local(uri)
    fs = _fs()
    src = str(uri).rstrip('/')
    local = Path(tempfile.mkdtemp(prefix='los_cox_data_'))
    entries = [e for e in fs.ls(src, detail=True) if e['type'] == 'file']
    if not entries:
        raise FileNotFoundError(f'no files under {uri}')
    for entry in entries:
        name = entry['name'].rsplit('/', 1)[-1]
        if any(fnmatch.fnmatch(name, pattern) for pattern in exclude):
            log(f'[io] skip {name} (excluded)')
            continue
        fs.get(entry['name'], str(local / name))
        log(f'[io] downloaded {name}')
    return local


def upload_dir(local_dir, dest_uri) -> str:
    """Copy the contents of local_dir to dest_uri (gs:// via gcsfs, otherwise shutil.copytree)."""
    local_dir = Path(local_dir)
    dest = str(dest_uri).rstrip('/')
    if is_gcs(dest):
        fs = _fs()
        for path in sorted(p for p in local_dir.rglob('*') if p.is_file()):
            fs.put_file(str(path), f'{dest}/{path.relative_to(local_dir).as_posix()}')
        return dest
    target = resolve_local(dest)
    shutil.copytree(local_dir, target, dirs_exist_ok=True)
    return str(target)


def _md5_local(path: Path) -> str:
    digest = hashlib.md5()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(uri) -> str:
    """md5 (hex) of a single file; for GCS objects the stored md5Hash is used without downloading."""
    if is_gcs(uri):
        info = _fs().info(str(uri))
        md5 = info.get('md5Hash')
        if not md5:
            raise ValueError(f'{uri} has no md5Hash (composite object?)')
        return base64.b64decode(md5).hex()
    return _md5_local(resolve_local(uri))


def file_md5s(directory, names) -> dict:
    """md5 per file name inside a local directory."""
    directory = Path(directory)
    return {name: _md5_local(directory / name) for name in names}
