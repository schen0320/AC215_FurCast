"""Build current and combined v2 ZIPs: python cli.py --clean."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.austin_artifacts import fetch_raw, file_hash, publish_zip, write_output


def build_datasets(raw, root):
    """Build both bundles locally. Shared by the CLI and offline verification."""
    from los_cox_data.furcast_data import CURRENT_CUTOFFS
    from los_cox_data.build_combined import build_combined
    raw, root = Path(raw), Path(root)
    built, current, combined = root/'episodes', root/'current', root/'combined'
    commands = [
        ['los_cox_data.furcast_data', 'austin', '--era', 'current',
         '--intakes', str(raw/'pyqf-r2dc.json'), '--outcomes', str(raw/'gsvs-ypi7.json'),
         '--cutoff', CURRENT_CUTOFFS['test'], '--out', str(built)],
        ['los_cox_data.export_competing_arrays', '--input', str(built), '--out', str(current)],
    ]
    for command in commands:
        subprocess.run([sys.executable, '-u', '-m', *command], check=True)
    build_combined(raw, current, combined)
    return {'current': current, 'combined': combined}


def add_manifest(directory, kind, uri, raw_uri, source_manifest):
    from los_cox_data.furcast_data import CURRENT_CUTOFFS
    from los_cox.scripts.export_split_ids import export
    files = {p.name: {'md5': file_hash(p, 'md5'), 'sha256': file_hash(p), 'size': p.stat().st_size}
             for p in sorted(directory.iterdir()) if p.is_file() and p.name != 'manifest.json'}
    split_ids = export(directory, 'v2', directory/'splits')
    manifest = {
        'complete': True, 'dataset': 'austin_los/'+kind+'_competing', 'data_version': 'v2',
        'uri': uri, 'raw_uri': raw_uri, 'source_snapshot': source_manifest,
        'git_commit': os.getenv('GIT_SHA', 'unknown'), 'cutoffs': CURRENT_CUTOFFS,
        'files': files, 'split_ids': split_ids,
        # Compatibility field for the trainer; this is not a DVC publication.
        'dvc_md5': hashlib.md5(json.dumps(files, sort_keys=True).encode()).hexdigest(),
        'fingerprint_source': 'pipeline-content-manifest-md5-not-dvc',
    }
    (directory/'manifest.json').write_text(json.dumps(manifest, indent=2))


def process(project, raw_uri, current_uri, combined_uri, client=None):
    if current_uri == combined_uri or raw_uri in (current_uri, combined_uri):
        raise ValueError('Raw, current and combined artifact URIs must be distinct')
    if client is None:
        from google.cloud import storage
        client = storage.Client(project=project)
    uris = {'current': current_uri, 'combined': combined_uri}
    with tempfile.TemporaryDirectory(prefix='austin-processor-') as tmp:
        root = Path(tmp)
        raw = root/'raw'
        source = fetch_raw(client, raw_uri, raw,
                           datasets=('pyqf-r2dc', 'gsvs-ypi7', 'wter-evkm', '9t4d-g238'))
        bundles = build_datasets(raw, root)
        # Finish both datasets and manifests before publishing either. GCS ZIP
        # replacements are individually atomic, not an atomic two-object commit.
        for kind, directory in bundles.items():
            add_manifest(directory, kind, uris[kind], raw_uri, source)
        for kind, directory in bundles.items():
            publish_zip(client, directory, uris[kind])
    return uris


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    root = os.getenv('DATA_BUCKET', 'gs://ac215-furcast').rstrip('/')+'/austin/v2'
    p.add_argument('--clean', action='store_true', required=True)
    p.add_argument('--project', default=os.getenv('PROJECT_ID'))
    p.add_argument('--raw-uri', default=os.getenv('AUSTIN_RAW_URI', root+'/raw.zip'))
    p.add_argument('--current-uri', '--output-uri', dest='current_uri',
                   default=os.getenv('AUSTIN_CURRENT_DATA_URI', root+'/current/clean.zip'))
    p.add_argument('--combined-uri', default=os.getenv('AUSTIN_COMBINED_DATA_URI', root+'/combined/clean.zip'))
    p.add_argument('--current-output-path', '--output-path', dest='current_output_path')
    p.add_argument('--combined-output-path')
    a = p.parse_args(argv)
    if not a.project:
        p.error('Set PROJECT_ID or pass --project')
    uris = process(a.project, a.raw_uri, a.current_uri, a.combined_uri)
    write_output(a.current_output_path, uris['current'])
    write_output(a.combined_output_path, uris['combined'])
    print(json.dumps({'stage': 'data_processor', 'status': 'succeeded', **uris}))


if __name__ == '__main__':
    main()
