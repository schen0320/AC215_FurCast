#!/usr/bin/env python3
"""Publish a prevalidated release with existing ADC and create-only GCS writes.

The shell publisher owns release/DVC approval. This helper verifies its complete
manifest locally, then commits manifest.json last. GCS MD5 metadata verification
is separate from the publisher's subsequent independent download/SHA256 check.
"""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from urllib.parse import urlsplit


class PublicationError(Exception):
    """A safe error code, without backend messages or credential values."""

    def __init__(self, code, stage, **details):
        super().__init__(code)
        self.code, self.stage, self.details = code, stage, details
        self.progress = {}


@dataclass(frozen=True)
class Artifact:
    name: str
    path: Path
    size: int
    md5: str
    sha256: str


def destination(uri):
    parsed = urlsplit(uri)
    parts = parsed.path.strip('/').split('/')
    if (parsed.scheme != 'gs' or not re.fullmatch(r'[a-z0-9][a-z0-9._-]*', parsed.netloc)
            or parsed.query or parsed.fragment or not parsed.path.strip('/')
            or any(p in ('', '.', '..') for p in parts) or '\\' in parsed.path
            or any(ord(c) < 32 for c in uri)):
        raise PublicationError('invalid_destination', 'local_preflight')
    prefix = '/'.join(parts) + '/'
    return parsed.netloc, prefix, f'gs://{parsed.netloc}/{prefix[:-1]}'


def _directory(path):
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise PublicationError('expected_regular_directory', 'local_preflight')
    return path


def _basename(name):
    if (not isinstance(name, str) or not name or name in ('.', '..')
            or len(PurePosixPath(name).parts) != 1 or '/' in name or '\\' in name
            or any(ord(c) < 32 for c in name)):
        raise PublicationError('unsafe_manifest_path', 'local_preflight')
    return name


def _hash_file(path, name):
    if path.is_symlink() or not path.is_file():
        raise PublicationError('expected_regular_file', 'local_preflight')
    before = path.stat()
    md5, sha256, size = hashlib.md5(), hashlib.sha256(), 0
    with path.open('rb') as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise PublicationError('source_changed', 'local_preflight')
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            md5.update(chunk)
            sha256.update(chunk)
            size += len(chunk)
        after = os.fstat(stream.fileno())
    fingerprint = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
    if path.is_symlink() or fingerprint(before) != fingerprint(after) or fingerprint(after) != fingerprint(path.stat()):
        raise PublicationError('source_changed', 'local_preflight')
    return Artifact(name, path, size, md5.hexdigest(), sha256.hexdigest())


def _members(root, entries, prefix=''):
    root = _directory(root)
    if not isinstance(entries, dict) or not entries:
        raise PublicationError('empty_or_invalid_manifest_entries', 'local_preflight')
    expected = {_basename(name) for name in entries}
    if {p.name for p in root.iterdir()} != expected:
        raise PublicationError('local_inventory_mismatch', 'local_preflight')
    artifacts = []
    for name in sorted(expected):
        spec = entries[name]
        if (not isinstance(spec, dict) or type(spec.get('size')) is not int or spec['size'] < 0
                or not isinstance(spec.get('md5'), str) or not re.fullmatch('[0-9a-f]{32}', spec['md5'])
                or ('sha256' in spec and (not isinstance(spec['sha256'], str)
                    or not re.fullmatch('[0-9a-f]{64}', spec['sha256'])))):
            raise PublicationError('invalid_file_digest_or_size', 'local_preflight')
        artifact = _hash_file(root / name, prefix + name)
        if (artifact.size != spec['size'] or artifact.md5 != spec['md5']
                or ('sha256' in spec and artifact.sha256 != spec['sha256'])):
            raise PublicationError('local_digest_or_size_mismatch', 'local_preflight')
        artifacts.append(artifact)
    return artifacts


def prepare_upload(uri, core, stage, provenance):
    bucket, prefix, canonical = destination(uri)
    stage = _directory(stage)
    manifest_artifact = _hash_file(stage / 'manifest.json', 'manifest.json')
    try:
        manifest = json.loads(manifest_artifact.path.read_text())
    except (ValueError, UnicodeError):
        raise PublicationError('invalid_manifest_JSON', 'local_preflight') from None
    if (not isinstance(manifest, dict) or manifest.get('dry_run') is not False
            or manifest.get('pending') != [] or manifest.get('upload_performed') is False):
        raise PublicationError('dry_run_or_pending_release', 'local_preflight')
    if destination(manifest.get('uri', ''))[:2] != (bucket, prefix):
        raise PublicationError('manifest_destination_mismatch', 'local_preflight')
    artifacts = _members(core, manifest.get('files'))
    if any(a.name in ('manifest.json', 'splits', 'provenance') for a in artifacts):
        raise PublicationError('reserved_object_name', 'local_preflight')
    for field, actual in [('dvc_nfiles', len(artifacts)), ('dvc_size', sum(a.size for a in artifacts))]:
        if field in manifest and manifest[field] != actual:
            raise PublicationError('core_count_or_size_mismatch', 'local_preflight')
    splits = manifest.get('split_ids')
    if not isinstance(splits, dict) or not splits:
        raise PublicationError('missing_split_manifest', 'local_preflight')
    split_entries = {}
    for name, spec in splits.items():
        if not isinstance(name, str) or not name.startswith('splits/'):
            raise PublicationError('unsafe_split_path', 'local_preflight')
        basename = _basename(name[len('splits/'):])
        if not basename.endswith('.csv'):
            raise PublicationError('unsafe_split_path', 'local_preflight')
        split_entries[basename] = spec
    artifacts += _members(stage / 'splits', split_entries, 'splits/')
    companion = manifest.get('provenance')
    if companion is not None:
        if not provenance or not isinstance(companion, dict) or companion.get('prefix') != 'provenance/':
            raise PublicationError('invalid_provenance_manifest', 'local_preflight')
        prov = _members(provenance, companion.get('files'), 'provenance/')
        for field, actual in [('dvc_nfiles', len(prov)), ('dvc_size', sum(a.size for a in prov))]:
            if field in companion and companion[field] != actual:
                raise PublicationError('provenance_count_or_size_mismatch', 'local_preflight')
        artifacts += prov
    elif provenance:
        raise PublicationError('unmanifested_provenance', 'local_preflight')
    if _hash_file(manifest_artifact.path, 'manifest.json') != manifest_artifact:
        raise PublicationError('source_changed', 'local_preflight')
    if len({a.name for a in artifacts}) != len(artifacts):
        raise PublicationError('duplicate_object_name', 'local_preflight')
    return bucket, prefix, canonical, artifacts, manifest_artifact


def _client():
    # SDK discovers existing ADC. No login or credential export is performed.
    from google.cloud import storage
    return storage.Client(project=os.environ.get('PROJECT_ID'))


def _cloud(stage, operation):
    try:
        return operation()
    except PublicationError:
        raise
    except Exception as exc:
        code = getattr(exc, 'code', None)
        try:
            code = int(code) if code is not None else None
        except (TypeError, ValueError):
            code = None
        raise PublicationError('cloud_request_failed', stage,
                               error_class=type(exc).__name__, http_status=code) from None


def assert_absent(uri, *, client=None):
    bucket, prefix, canonical = destination(uri)
    client = client if client is not None else _cloud('create_client', _client)
    objects = _cloud('absence_check', lambda: list(client.list_blobs(
        bucket, prefix=prefix, max_results=1, page_size=1, timeout=60, retry=None)))
    if objects:
        raise PublicationError('destination_not_empty', 'absence_check')
    return {'status': 'absent', 'destination': canonical, 'listed_objects': 0,
            'upload_performed': False}


def _check_metadata(blob, artifact):
    expected = base64.b64encode(bytes.fromhex(artifact.md5)).decode('ascii')
    if blob.size != artifact.size or blob.md5_hash != expected:
        raise PublicationError('remote_digest_or_size_mismatch', 'metadata_check')


def _verify_object_set(client, bucket, prefix, artifacts):
    objects = _cloud('exact_prefix_check', lambda: list(client.list_blobs(
        bucket, prefix=prefix, timeout=60, retry=None)))
    expected = {prefix + a.name: a for a in artifacts}
    if len(objects) != len(expected) or {b.name for b in objects} != set(expected):
        raise PublicationError('remote_object_set_mismatch', 'exact_prefix_check')
    for blob in objects:
        _check_metadata(blob, expected[blob.name])


def publish(uri, core, stage, provenance='', *, client=None):
    # Complete local preflight precedes client construction, listing or writes.
    bucket, prefix, canonical, artifacts, manifest = prepare_upload(uri, core, stage, provenance)
    progress = {'destination': canonical, 'upload_attempts': 0,
                'uploaded_object_checks_passed': 0, 'root_manifest_upload_attempted': False,
                'root_manifest_metadata_verified': False}
    try:
        client = client if client is not None else _cloud('create_client', _client)
        assert_absent(uri, client=client)
        target = client.bucket(bucket)

        def upload(artifact):
            if _hash_file(artifact.path, artifact.name) != artifact:
                raise PublicationError('source_changed', 'before_upload')
            blob = target.blob(prefix + artifact.name)
            if artifact.name == 'manifest.json':
                progress['root_manifest_upload_attempted'] = True
            progress['upload_attempts'] += 1
            _cloud('upload_object', lambda: blob.upload_from_filename(
                str(artifact.path), if_generation_match=0, checksum='md5', timeout=90, retry=None))
            generation = blob.generation
            if generation is None:
                raise PublicationError('missing_object_generation', 'metadata_check')
            _cloud('reload_metadata', lambda: blob.reload(
                if_generation_match=generation, timeout=60, retry=None))
            _check_metadata(blob, artifact)
            if _hash_file(artifact.path, artifact.name) != artifact:
                raise PublicationError('source_changed', 'after_upload')
            progress['uploaded_object_checks_passed'] += 1

        for artifact in artifacts:
            upload(artifact)
        _verify_object_set(client, bucket, prefix, artifacts)
        upload(manifest)
        progress['root_manifest_metadata_verified'] = True
        _verify_object_set(client, bucket, prefix, artifacts + [manifest])
        return {'status': 'published', **progress, 'object_count': len(artifacts) + 1,
                'total_bytes': sum(a.size for a in artifacts) + manifest.size,
                'if_generation_match': 0, 'no_overwrites': True,
                'root_manifest_published_last': True, 'exact_prefix_metadata_verified': True,
                'checksum': 'md5', 'local_SHA256_verified': True,
                'independent_download_readback_performed': False}
    except PublicationError as exc:
        exc.progress = progress.copy()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    absent = commands.add_parser('absent')
    absent.add_argument('destination')
    upload = commands.add_parser('upload')
    for name in ['destination', 'local_core', 'stage', 'provenance_dir']:
        upload.add_argument(name)
    args = parser.parse_args(argv)
    try:
        receipt = (assert_absent(args.destination) if args.command == 'absent' else
                   publish(args.destination, args.local_core, args.stage, args.provenance_dir))
    except PublicationError as exc:
        print(json.dumps({'status': 'failed', 'error': exc.code, 'stage': exc.stage,
                          **exc.details, **exc.progress}), file=sys.stderr)
        return 1
    except Exception as exc:
        # Never echo raw SDK exceptions: they may contain identities or tokens.
        print(json.dumps({'status': 'failed', 'error': 'unexpected_failure',
                          'error_class': type(exc).__name__}), file=sys.stderr)
        return 1
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
