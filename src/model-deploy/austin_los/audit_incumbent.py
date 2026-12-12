"""Read-only audit of existing Austin Cloud Run bindings and GCS baseline evidence.

Never asserts that control-plane bindings attest in-memory model bytes.
Never reads historical test labels or changes aliases, IAM or deployments.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse


def audit(out, project='ac215-508611', region='us-central1', service='furcast-austin-los'):
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    from google.cloud import storage
    import yaml
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    credentials, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
    session = AuthorizedSession(credentials)
    response = session.get(f'https://run.googleapis.com/v2/projects/{project}/locations/{region}/services/{service}', timeout=60)
    response.raise_for_status()
    current = response.json()
    allowed = {'AUSTIN_DVC_REMOTE', 'AUSTIN_ADOPTION_MODEL_URI'}
    containers = current['template']['containers']
    bindings = {item['name']: item['value'] for container in containers for item in container.get('env', [])
                if item['name'] in allowed and 'value' in item}
    report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'service': service,
              'latest_ready_revision': current.get('latestReadyRevision'), 'traffic': current.get('trafficStatuses', []),
              'images': [container['image'] for container in containers], 'bindings': bindings,
              'files': {}, 'baseline_verified': False, 'runtime_bytes_attested': False}
    client = storage.Client(project=project, credentials=credentials)
    def fetch(uri, relative):
        location = urlparse(uri)
        blob = client.bucket(location.netloc).blob(location.path.lstrip('/'))
        blob.reload()
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        blob.download_to_filename(str(path), if_generation_match=int(blob.generation))
        report['files'][relative] = {'uri': uri, 'generation': str(blob.generation),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size}
        return path
    adoption = bindings.get('AUSTIN_ADOPTION_MODEL_URI')
    if adoption:
        for name in ('model.joblib', 'preprocessor.joblib', 'schema.json', 'config.yaml'):
            fetch(adoption.rstrip('/') + '/' + name, 'lgbm/' + name)
    remote = bindings.get('AUSTIN_DVC_REMOTE')
    root = Path(__file__).resolve().parents[3]
    if remote:
        for pointer, file, target in [
            ('results/austin_los/product_v1.dvc', 'models/M1.joblib', 'cox/model.joblib'),
            ('results/austin_los/austin_current_competing.dvc', 'train_fitted_preprocessor.joblib', 'cox/preprocessor.joblib')]:
            # Repository pointers are evidence, not proven image-bundled pointers.
            digest = yaml.safe_load((root / pointer).read_text())['outs'][0]['md5']
            uri = remote.rstrip('/') + '/files/md5/' + digest[:2] + '/' + digest[2:]
            directory = json.loads(fetch(uri, 'dvc/' + Path(pointer).name + '.json').read_text())
            entry = next(item for item in directory if item['relpath'] == file)
            md5 = entry['md5']
            path = fetch(remote.rstrip('/') + '/files/md5/' + md5[:2] + '/' + md5[2:], target)
            if hashlib.md5(path.read_bytes()).hexdigest() != md5:
                raise ValueError('DVC content hash mismatch')
    # Read only train/validation membership, never old final-test targets.
    for kind in ('current_competing', 'combined_competing'):
        for name in ('manifest.json', 'labels_train.csv', 'labels_validation.csv'):
            fetch(f'gs://ac215-furcast/processed/austin_los/{kind}/v1/{name}', f'data/{kind}/{name}')
    report['limitations'] = [
        'Cloud Run configuration is not an in-memory model hash attestation.',
        'Cox DVC pointers were read from this checkout, not extracted from the deployed image.',
        'Downloaded train/validation membership must be tied to exact fitted checkpoints before marking provenance complete.',
        'Legacy and current source animal IDs have no verified cross-system identity mapping.']
    (out / 'audit.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({'status': 'read_only_evidence_downloaded', 'report': str(out / 'audit.json'),
                      'baseline_verified': False, 'files': len(report['files'])}))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    audit(args.out)


if __name__ == '__main__':
    main()
