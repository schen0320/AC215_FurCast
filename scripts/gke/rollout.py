"""Apply one release, verify it, and restore the pre-apply resources on failure."""
import argparse
import copy
import json
from pathlib import Path
import subprocess

CONTEXT = 'gke_ac215-508611_us-central1_furcast-demo'
NAMESPACE = 'furcast'
ROOT = Path(__file__).resolve().parents[2]


def kubectl(*args):
    return subprocess.check_output(['kubectl', '--context', CONTEXT, '-n', NAMESPACE, *args], text=True)


def clean(obj):
    obj = copy.deepcopy(obj)
    obj.pop('status', None)
    for key in ('uid', 'resourceVersion', 'generation', 'creationTimestamp', 'managedFields', 'selfLink'):
        obj['metadata'].pop(key, None)
    obj['metadata'].get('annotations', {}).pop('kubectl.kubernetes.io/last-applied-configuration', None)
    return obj


def wait_ready(names):
    for name in names:
        print(kubectl('rollout', 'status', 'deployment/' + name, '--timeout=600s'), flush=True)


def health():
    subprocess.run(['bash', str(ROOT / 'scripts/gke/verify.sh')], check=True)


def rollout(manifest, out, *, rehearse=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    desired = json.loads(Path(manifest).read_text())
    names = [o['metadata']['name'] for o in desired['items'] if o['kind'] == 'Deployment']
    if not names or any(o.get('kind') == 'Secret' for o in desired['items']):
        raise ValueError('Deployment required; secrets forbidden')
    if any(o['metadata'].get('namespace') != NAMESPACE for o in desired['items']):
        raise ValueError('Wrong deployment namespace')
    previous = []
    for item in desired['items']:
        raw = kubectl('get', item['kind'], item['metadata']['name'], '--ignore-not-found', '-o', 'json')
        if raw.strip():
            previous.append(clean(json.loads(raw)))
    # Application image releases preserve an already-promoted Austin model binding.
    if len(names) > 1:
        old_austin = next(o for o in previous if o['kind'] == 'Deployment' and o['metadata']['name'] == 'austin')
        old_pod = old_austin['spec']['template']
        model_version = old_pod.get('metadata', {}).get('annotations', {}).get('furcast.io/model-release-sha256')
        if model_version:
            new_austin = next(o for o in desired['items'] if o['kind'] == 'Deployment' and o['metadata']['name'] == 'austin')
            new_pod = new_austin['spec']['template']
            new_pod.setdefault('metadata', {}).setdefault('annotations', {})['furcast.io/model-release-sha256'] = model_version
            old_container = next(c for c in old_pod['spec']['containers'] if c['name'] == 'austin')
            new_container = next(c for c in new_pod['spec']['containers'] if c['name'] == 'austin')
            new_container['envFrom'] = copy.deepcopy(old_container['envFrom'])
    old_names = {o['metadata']['name'] for o in previous if o['kind'] == 'Deployment'}
    if set(names) != old_names:
        raise ValueError('Existing deployment snapshot required for every rollout target')
    snapshot = out / 'previous.json'
    snapshot.write_text(json.dumps({'apiVersion': 'v1', 'kind': 'List', 'items': previous}, indent=2))
    # Rehearsal creates a real Austin rollout, without changing the model or image.
    if rehearse:
        austin = next(o for o in desired['items'] if o['kind'] == 'Deployment' and o['metadata']['name'] == 'austin')
        austin['spec']['template'].setdefault('metadata', {}).setdefault('annotations', {})['furcast.io/rollback-rehearsal'] = out.name
    target = out / 'target.json'
    target.write_text(json.dumps(desired, indent=2))
    kubectl('apply', '--dry-run=server', '-f', str(target))
    report = {'status': 'pending', 'rehearsal': rehearse, 'deployments': names, 'rollback': 'not_needed'}
    try:
        print(kubectl('apply', '-f', str(target)), flush=True)
        wait_ready(names)
        health()
        if rehearse:
            raise RehearsalFailure('Injected post-health failure to verify real restoration')
        report['status'] = 'deployed_and_healthy'
    except Exception as error:
        report.update(status='deployment_failed', failure=str(error), rollback='started')
        try:
            # Restore entire prior Deployment specs, including previous immutable ConfigMap refs.
            print(kubectl('apply', '-f', str(snapshot)), flush=True)
            wait_ready(names)
            health()
            report.update(rollback='verified', status='rolled_back')
        except Exception as recovery:
            report.update(rollback='failed', rollback_error=str(recovery))
            raise
        if not isinstance(error, RehearsalFailure):
            raise
    finally:
        (out / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


class RehearsalFailure(RuntimeError):
    pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--rehearse-rollback', action='store_true')
    args = parser.parse_args()
    print(json.dumps(rollout(args.manifest, args.out, rehearse=args.rehearse_rollback)))


if __name__ == '__main__':
    main()
