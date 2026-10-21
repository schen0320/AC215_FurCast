"""Push actual tracked payloads, then verify a fresh-cache pull from GCS.

Authenticate locally with gcloud auth application-default login first.
Repeat --target to verify a subset; omitting it verifies all six deliveries.
This script never prints or copies credentials and never changes bucket IAM.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
POINTERS = [
    'raw/pawpularity.zip.dvc',
    'results/pawpularity/delivery.dvc',
    'results/pawpularity/reference.dvc',
    'results/pawpularity/experiments/baseline_v1.dvc',
    'results/petfinder_adoption/preprocessing.dvc',
    'results/petfinder_adoption/experiments/baseline_v1.dvc',
]


def inventory(root, pointer):
    """Record the bytes read, rejecting files that change during hashing."""
    payload = root / pointer[:-4]
    files = [payload] if payload.is_file() else sorted(
        path for path in payload.rglob('*') if path.is_file())
    if not files:
        raise FileNotFoundError('Missing real payload')
    result = {}
    for path in files:
        digest = hashlib.sha256()
        size = 0
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
                size += len(block)
            after = path.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (
                after.st_size, after.st_mtime_ns, after.st_ino) or size != before.st_size:
            raise ValueError('Payload changed while hashing')
        result[str(path.relative_to(root))] = {
            'sha256': digest.hexdigest(), 'size': size}
    return result


def run(command, root, report, stage, target=None, capture=False):
    report['stage'], report['target'] = stage, target
    return subprocess.run(command, cwd=root, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None)


def check_remote_urls(root, dvc, report):
    """Reject local URL overrides while leaving local authentication settings alone."""
    def urls(arguments):
        output = run([dvc, 'remote', 'list', *arguments], root, report,
                     'remote_validation', capture=True).stdout
        # DVC's terminal renderer expands tab separators into spaces.
        return {fields[0]: fields[1] for line in output.splitlines()
                if len(fields := line.split()) >= 2}

    versioned, effective = urls(['--project']), urls([])
    if not versioned or any(not url.startswith('gs://') or effective.get(name) != url
                            for name, url in versioned.items()):
        raise ValueError('Effective remote URLs must match the versioned GCS URLs')
    report['source_remote_urls_match_versioned'] = True


def isolated_consumer(root, dest, dvc, selected, report, metadata=None):
    run(['git', 'init', '-q'], dest, report, 'consumer_init')
    run([dvc, 'init', '-q'], dest, report, 'consumer_init')
    # Only the versioned config and selected pointers cross this boundary.
    # Never copy config.local, the source cache, or credential files.
    if metadata is None:
        metadata = {name: (root / name).read_bytes() for name in ['.dvc/config', *selected]}
    for name, data in metadata.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    cache = dest / '.dvc/cache'
    cache.mkdir(exist_ok=True)
    # An explicit local setting overrides project/global/shared cache settings.
    run([dvc, 'cache', 'dir', '--local', str(cache)], dest, report, 'cache_isolation')
    actual = run([dvc, 'cache', 'dir'], dest, report, 'cache_isolation',
                 capture=True).stdout.strip()
    if Path(actual).resolve() != cache.resolve() or any(cache.iterdir()):
        raise ValueError('Consumer cache must resolve to the new empty local cache')
    report['consumer_cache'] = {
        'explicit_local_cache': True, 'empty_before_pull': True,
        'resolved_to_isolated_cache': True}
    report['fresh_cache'] = True


def publish(root, dvc, selected, report):
    """Preflight the entire selection before uploading any target."""
    before = {}
    report['stage'], report['target'] = 'preflight', None
    if not (root / '.dvc/config').is_file():
        raise FileNotFoundError('Missing versioned DVC configuration')
    metadata = {'.dvc/config': (root / '.dvc/config').read_bytes()}
    report['versioned_config_sha256'] = hashlib.sha256(metadata['.dvc/config']).hexdigest()
    for pointer in selected:
        report['target'] = pointer
        if not (root / pointer).is_file():
            raise FileNotFoundError('Missing DVC pointer')
        metadata[pointer] = (root / pointer).read_bytes()
        before[pointer] = inventory(root, pointer)
        report['targets'][pointer].update(
            pointer_sha256=hashlib.sha256(metadata[pointer]).hexdigest(),
            file_count=len(before[pointer]),
            total_bytes=sum(item['size'] for item in before[pointer].values()),
            files=before[pointer])
    check_remote_urls(root, dvc, report)
    for pointer in selected:
        run([dvc, 'push', pointer], root, report, 'push', pointer)
        report['targets'][pointer]['push_verified'] = True
    with tempfile.TemporaryDirectory(prefix='furcast-gcs-consumer-') as tmp:
        dest = Path(tmp)
        isolated_consumer(root, dest, dvc, selected, report, metadata)
        for pointer in selected:
            run([dvc, 'pull', pointer], dest, report, 'fresh_pull', pointer)
            report['stage'], report['target'] = 'restored_verification', pointer
            if inventory(dest, pointer) != before[pointer]:
                raise ValueError('Restored payload hashes or sizes differ from source')
            report['targets'][pointer]['fresh_pull_verified'] = True
        # Recheck every source after all pulls, including targets restored earlier.
        for pointer in selected:
            report['stage'], report['target'] = 'source_recheck', pointer
            if inventory(root, pointer) != before[pointer]:
                raise ValueError('Source payload changed during publication')
        for name, data in metadata.items():
            report['stage'], report['target'] = 'source_metadata_recheck', name
            if (root / name).read_bytes() != data:
                raise ValueError('Source pointer or versioned configuration changed')
    for pointer in selected:
        report['targets'][pointer]['roundtrip_verified'] = True
    all_six = set(selected) == set(POINTERS)
    report.update(
        status='passed' if all_six else 'passed_selected_targets',
        selected_targets_roundtrip_verified=True, all_six_verified=all_six,
        gcs_roundtrip_verified=all_six, gcs_push_verified=all_six,
        gcs_fresh_pull_verified=all_six,
        files_verified=sum(item['file_count'] for item in report['targets'].values()),
        total_bytes=sum(item['total_bytes'] for item in report['targets'].values()),
        stage='complete', target=None)


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--dvc', default='dvc', help='DVC executable with the gs extra installed')
    result.add_argument('--report', type=Path, default=Path('outputs/gcs_roundtrip.json'))
    result.add_argument('--target', action='append', choices=POINTERS,
                        help='Existing DVC pointer to publish; repeat for several. Default: all six.')
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    selected = list(dict.fromkeys(args.target or POINTERS))
    report = {
        'status': 'running', 'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'pointers': selected, 'fresh_cache': False,
        'scope': 'all_six' if set(selected) == set(POINTERS) else 'selected_targets',
        'all_six_verified': False, 'selected_targets_roundtrip_verified': False,
        'gcs_roundtrip_verified': False, 'gcs_push_verified': False,
        'gcs_fresh_pull_verified': False, 'stage': 'preflight', 'target': None,
        'targets': {pointer: {'push_verified': False, 'fresh_pull_verified': False,
                              'roundtrip_verified': False} for pointer in selected},
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    exit_code = 0
    try:
        dvc = shutil.which(args.dvc)
        if not dvc:
            raise FileNotFoundError('Install dvc[gs] before running this script')
        report['git_commit'] = run(['git', 'rev-parse', 'HEAD'], ROOT, report,
                                   'source_revision', capture=True).stdout.strip()
        publish(ROOT, dvc, selected, report)
    except Exception as error:
        exit_code = error.returncode if isinstance(error, subprocess.CalledProcessError) else 1
        report.update(status='failed', failure={
            'stage': report['stage'], 'target': report['target'],
            'selected_targets': selected, 'exit_code': exit_code,
            'error_type': type(error).__name__,
        })
        # Do not serialize exception text or process output: either can contain credentials.
        print(f'Publication failed at {report["stage"]}. Report: {args.report}', file=sys.stderr)
    finally:
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        args.report.write_text(json.dumps(report, indent=2) + '\n')
    if not exit_code:
        print(f'Verified {len(selected)}/6 targets through GCS. Report: {args.report}')
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
