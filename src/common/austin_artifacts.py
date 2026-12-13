"""Single-object ZIP artifacts, overwritten on successful upload (v2)."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import tempfile
from urllib.parse import urlparse
import zipfile


def location(uri):
    p = urlparse(uri)
    if p.scheme != 'gs' or not p.netloc or not p.path.strip('/') or p.query or p.fragment:
        raise ValueError('Expected gs://bucket/nonempty-path')
    return p.netloc, p.path.strip('/')


def file_hash(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def upload(client, path, uri):
    bucket, name = location(uri)
    # GCS replaces the object only after upload completes; previous v2 survives failures.
    client.bucket(bucket).blob(name).upload_from_filename(str(path))


def publish_zip(client, directory, uri):
    directory = Path(directory)
    if not (directory/'manifest.json').is_file():
        raise ValueError('manifest.json is required')
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp)/'artifact.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in sorted(directory.rglob('*')):
                if p.is_file():
                    z.write(p, p.relative_to(directory).as_posix())
        upload(client, archive, uri)
    return uri


def extract_zip(archive, target, exclude=()):
    import fnmatch
    target = Path(target)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name = PurePosixPath(info.filename)
            if name.is_absolute() or '..' in name.parts or '\\' in info.filename:
                raise ValueError('Unsafe archive member: ' + info.filename)
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Archive symlinks are not supported')
            if any(fnmatch.fnmatch(name.name, pattern) for pattern in exclude):
                continue
            z.extract(info, target)
    return target


def download_zip(client, uri, target):
    bucket, name = location(uri)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp)/'artifact.zip'
        client.bucket(bucket).blob(name).download_to_filename(str(archive))
        extract_zip(archive, target)
    return target


def fetch_raw(client, uri, target, datasets=('pyqf-r2dc', 'gsvs-ypi7')):
    download_zip(client, uri, target)
    manifest = json.loads((Path(target)/'manifest.json').read_text())
    if not manifest.get('complete'):
        raise ValueError('Incomplete raw snapshot')
    tables = {t['dataset_id']: t for t in manifest['tables']}
    for dataset in datasets:
        if dataset not in tables or not (Path(target)/(dataset+'.json')).is_file():
            raise ValueError('Raw snapshot missing ' + dataset + '; rerun the updated collector')
        if file_hash(Path(target)/(dataset+'.json')) != tables[dataset]['sha256']:
            raise ValueError('Raw checksum mismatch: ' + dataset)
    return manifest


def write_output(path, value):
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(value)
