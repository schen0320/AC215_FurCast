"""Part 1: python cli.py --clean --raw-uri gs://.../v2/raw.zip --output-uri gs://.../v2/clean.zip"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.austin_artifacts import fetch_raw, file_hash, publish_zip, write_output


def process(project, raw_uri, output_uri, client=None):
    from los_cox_data.furcast_data import CURRENT_CUTOFFS
    from los_cox.scripts.export_split_ids import export
    if client is None:
        from google.cloud import storage
        client = storage.Client(project=project)
    import hashlib
    version = 'v2'
    with tempfile.TemporaryDirectory(prefix='austin-processor-') as tmp:
        root = Path(tmp)
        raw, built, arrays = root / 'raw', root / 'episodes', root / 'arrays'
        source_manifest = fetch_raw(client, raw_uri, raw)
        commands = [
            ['los_cox_data.furcast_data', 'austin', '--era', 'current',
             '--intakes', str(raw / 'pyqf-r2dc.json'), '--outcomes', str(raw / 'gsvs-ypi7.json'),
             '--cutoff', CURRENT_CUTOFFS['test'], '--out', str(built)],
            ['los_cox_data.export_competing_arrays', '--input', str(built), '--out', str(arrays)],
        ]
        for command in commands:
            subprocess.run([sys.executable, '-u', '-m', *command], check=True)
        files = {p.name: {'md5': file_hash(p, 'md5'), 'sha256': file_hash(p), 'size': p.stat().st_size}
                 for p in sorted(arrays.iterdir()) if p.is_file()}
        split_ids = export(arrays, version, arrays / 'splits')
        fingerprint = hashlib.md5(json.dumps(files, sort_keys=True).encode()).hexdigest()
        manifest = {
            'complete': True, 'dataset': 'austin_los/current_competing', 'data_version': version,
            'uri': output_uri, 'raw_uri': raw_uri, 'source_snapshot': source_manifest,
            'git_commit': os.getenv('GIT_SHA', 'unknown'), 'cutoffs': CURRENT_CUTOFFS,
            'files': files, 'split_ids': split_ids,
            # Legacy trainer requires this key. This is a computed content fingerprint,
            # not a claim that this new snapshot is tracked by DVC or identical to v1.
            'dvc_md5': fingerprint, 'fingerprint_source': 'pipeline-content-manifest-md5-not-dvc',
        }
        (arrays / 'manifest.json').write_text(json.dumps(manifest, indent=2))
        publish_zip(client, arrays, output_uri)
    return output_uri


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--clean', action='store_true', required=True)
    p.add_argument('--project', default=os.getenv('PROJECT_ID'))
    p.add_argument('--raw-uri', default=os.getenv('AUSTIN_RAW_URI', os.getenv('DATA_BUCKET', 'gs://ac215-furcast').rstrip('/') + '/austin/v2/raw.zip'))
    p.add_argument('--output-uri', default=os.getenv('AUSTIN_DATA_URI', os.getenv('DATA_BUCKET', 'gs://ac215-furcast').rstrip('/') + '/austin/v2/clean.zip'))
    p.add_argument('--output-path')
    a = p.parse_args(argv)
    if not all((a.project, a.raw_uri, a.output_uri)):
        p.error('Set PROJECT_ID, AUSTIN_RAW_URI, AUSTIN_DATA_URI or pass the corresponding flags')
    uri = process(a.project, a.raw_uri, a.output_uri)
    write_output(a.output_path, uri)
    print(json.dumps({'stage': 'data_processor', 'status': 'succeeded', 'data_uri': uri}))


if __name__ == '__main__':
    main()
