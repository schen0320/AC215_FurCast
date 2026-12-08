"""Create-only, SHA256-verified Austin archives. No production pointer writes."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import tempfile
from urllib.parse import urlparse


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def location(uri, client=None):
    parsed = urlparse(uri)
    if parsed.scheme != 'gs' or not parsed.netloc or not parsed.path.strip('/') or parsed.query or parsed.fragment:
        raise ValueError('Expected gs://bucket/nonempty-prefix')
    if client is None:
        from google.cloud import storage
        client = storage.Client()
    return client.bucket(parsed.netloc), parsed.path.strip('/')


def safe_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or '\\' in name or str(path) != name:
        raise ValueError('Unsafe archive path')
    return path


def inventory(root):
    root = Path(root)
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('Archives cannot contain symlinks')
        if path.is_file() and path.name not in ('archive-manifest.json', 'publication.json'):
            result[path.relative_to(root).as_posix()] = {'sha256': digest(path), 'bytes': path.stat().st_size}
    if not result:
        raise ValueError('Empty archive')
    return result


def seal(root):
    """Manifest is the last local commit marker; archive contents may no longer change."""
    root = Path(root)
    content = {'schema_version': 1, 'files': inventory(root)}
    path = root / 'archive-manifest.json'
    if path.exists() and json.loads(path.read_text()) != content:
        raise ValueError('Sealed archive changed')
    path.write_text(json.dumps(content, indent=2, sort_keys=True) + '\n')
    return path


def put_verified(bucket, name, path, expected):
    from google.api_core.exceptions import PreconditionFailed
    blob = bucket.blob(name)
    try:
        blob.upload_from_filename(str(path), if_generation_match=0, checksum='auto')
    except PreconditionFailed:
        pass  # Retry is safe only if existing bytes are identical.
    blob.reload()
    generation = int(blob.generation)
    with tempfile.TemporaryFile() as stream:
        blob.download_to_file(stream, if_generation_match=generation, checksum='auto')
        stream.seek(0)
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'Immutable object conflict or corruption: {name}')
    return generation


def publish(root, uri, client=None):
    root = Path(root)
    manifest_path = seal(root)
    manifest = json.loads(manifest_path.read_text())
    bucket, prefix = location(uri, client)
    generations = {}
    for name, info in manifest['files'].items():
        generations[name] = put_verified(bucket, prefix + '/' + name, root / name, info['sha256'])
    if inventory(root) != manifest['files']:
        raise ValueError('Source changed during publication')
    # Consumers ignore prefixes without this final, verified commit marker.
    generations['archive-manifest.json'] = put_verified(
        bucket, prefix + '/archive-manifest.json', manifest_path, digest(manifest_path))
    report = {'status': 'gcs_roundtrip_verified', 'uri': uri, 'manifest_sha256': digest(manifest_path),
              'generations': generations, 'production_deployed': False}
    (root / 'publication.json').write_text(json.dumps(report, indent=2))
    return report


def restore(uri, destination, client=None):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    bucket, prefix = location(uri, client)
    manifest_blob = bucket.blob(prefix + '/archive-manifest.json')
    manifest_blob.reload()
    payload = manifest_blob.download_as_bytes(if_generation_match=int(manifest_blob.generation))
    manifest = json.loads(payload)
    for name, info in manifest['files'].items():
        path = destination / safe_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        blob = bucket.blob(prefix + '/' + name)
        blob.reload()
        blob.download_to_filename(str(path), if_generation_match=int(blob.generation), checksum='auto')
        if digest(path) != info['sha256'] or path.stat().st_size != info['bytes']:
            raise ValueError('Restored file checksum mismatch')
    (destination / 'archive-manifest.json').write_bytes(payload)
    return destination


def claim_batch(uri, batch_id, run_id, client=None):
    """One evaluation attempt across runners. Never automatically delete this claim."""
    from google.api_core.exceptions import PreconditionFailed
    bucket, prefix = location(uri, client)
    blob = bucket.blob(prefix + '/batches/' + str(safe_path(batch_id)) + '/consumed.json')
    try:
        blob.upload_from_string(json.dumps({'run_id': run_id, 'status': 'reserved_before_scoring'}),
                                content_type='application/json', if_generation_match=0)
    except PreconditionFailed as error:
        raise ValueError('Remote evaluation batch already consumed') from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    upload = sub.add_parser('publish')
    upload.add_argument('--run-dir', type=Path, required=True)
    upload.add_argument('--uri', required=True)
    download = sub.add_parser('restore')
    download.add_argument('--uri', required=True)
    download.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.action == 'publish':
        report = publish(args.run_dir, args.uri)
        print(json.dumps({key: report[key] for key in ('status', 'uri', 'manifest_sha256', 'production_deployed')}))
    else:
        print(restore(args.uri, args.out))


if __name__ == '__main__':
    main()
