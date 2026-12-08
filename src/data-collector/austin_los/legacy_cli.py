"""Part 1: python cli.py --search --output-uri gs://bucket/austin/v2/raw.zip"""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.austin_artifacts import publish_zip, write_output
from austin_los.fetch_public import main as fetch_public


def collect(project, output_uri, client=None):
    if client is None:
        from google.cloud import storage
        client = storage.Client(project=project)
    with tempfile.TemporaryDirectory(prefix='austin-collector-') as tmp:
        raw = Path(tmp) / 'raw'
        fetch_public(['--out', str(raw), '--datasets', 'pyqf-r2dc', 'gsvs-ypi7', 'wter-evkm', '9t4d-g238'])
        manifest = json.loads((raw/'manifest.json').read_text())
        manifest['data_version'] = 'v2'
        (raw/'manifest.json').write_text(json.dumps(manifest, indent=2))
        publish_zip(client, raw, output_uri)
    return output_uri


def main(argv=None):
    import os
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--search', action='store_true', required=True,
                   help='Download current and legacy Austin intake/outcome tables from the public API')
    p.add_argument('--project', default=os.getenv('PROJECT_ID'))
    p.add_argument('--output-uri', default=os.getenv('AUSTIN_RAW_URI', os.getenv('DATA_BUCKET', 'gs://ac215-furcast').rstrip('/') + '/austin/v2/raw.zip'))
    p.add_argument('--output-path', help='KFP output parameter file; not needed in Part 1')
    a = p.parse_args(argv)
    if not a.project or not a.output_uri:
        p.error('Set PROJECT_ID and AUSTIN_RAW_URI or pass --project/--output-uri')
    uri = collect(a.project, a.output_uri)
    write_output(a.output_path, uri)
    print(json.dumps({'stage': 'data_collector', 'status': 'succeeded', 'raw_uri': uri}))


if __name__ == '__main__':
    main()
