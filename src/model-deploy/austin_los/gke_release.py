"""Publish an eligible Austin model pair and roll out only the existing Austin Deployment."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import re
import shutil

import joblib

from los_cox.artifacts import load_artifact
from los_cox_deploy.release import REPO, sha256, smoke, verify_release
from los_cox_deploy.storage import publish


def require_eligible(release):
    if release.get('simulated') or release.get('evaluation_purpose') != 'promotion':
        raise ValueError('Only real independent promotion may deploy')
    if release.get('status') != 'validated' or release.get('gate', {}).get('eligible_for_deployment') is not True:
        raise ValueError('Performance gate has not authorized this release')
    if not release.get('gate', {}).get('policy_passed'):
        raise ValueError('Performance policy failed')


def stage(release_path, out):
    release, models = verify_release(release_path)
    require_eligible(release)
    smoke(models)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    austin = out / 'austin'
    (austin / 'lgbm').mkdir(parents=True)
    # Distributed serving expects the underlying Cox object, not the training wrapper.
    cox = load_artifact(models['cox_cs'] / 'model.joblib')
    joblib.dump(getattr(cox, 'model', cox), austin / 'M1.joblib')
    shutil.copyfile(models['cox_cs'] / 'preprocessor.joblib', austin / 'train_fitted_preprocessor.joblib')
    for name in ('model.joblib', 'preprocessor.joblib', 'schema.json'):
        shutil.copyfile(models['lgbm'] / name, austin / 'lgbm' / name)
    digest = sha256(release_path)
    prefix = 'distributed/austin-ms5-' + digest[:24]
    hashes = {p.relative_to(austin).as_posix(): sha256(p) for p in austin.rglob('*') if p.is_file()}
    plan = {'release_sha256': digest, 'artifact_prefix': prefix, 'artifact_hashes': hashes,
            'source_release': release, 'production_deployed': False}
    (out / 'model-release.json').write_text(json.dumps(plan, indent=2))
    return plan


def target(plan, current, expected_previous):
    annotation = current['spec']['template'].get('metadata', {}).get('annotations', {})
    if not re.fullmatch(r'[a-f0-9]{64}', expected_previous):
        raise ValueError('A verified previous model release SHA256 is required')
    if annotation.get('furcast.io/model-release-sha256') != expected_previous:
        raise ValueError('Current model version changed or has not been bootstrapped; refusing overwrite')
    deployment = copy.deepcopy(current)
    deployment.pop('status', None)
    for key in ('uid', 'resourceVersion', 'generation', 'creationTimestamp', 'managedFields'):
        deployment['metadata'].pop(key, None)
    name = 'austin-ms5-' + plan['release_sha256'][:20]
    pod = deployment['spec']['template']
    pod['metadata'].setdefault('annotations', {})['furcast.io/model-release-sha256'] = plan['release_sha256']
    container = next(c for c in pod['spec']['containers'] if c['name'] == 'austin')
    container['envFrom'] = [{'configMapRef': {'name': name}}]
    config = {'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {'name': name, 'namespace': 'furcast'},
        'immutable': True, 'data': {'FURCAST_ARTIFACT_BUCKET': 'ac215-furcast',
        'FURCAST_ARTIFACT_PREFIX': plan['artifact_prefix'], 'FURCAST_ARTIFACT_SHA256': json.dumps(plan['artifact_hashes'], sort_keys=True)}}
    return {'apiVersion': 'v1', 'kind': 'List', 'items': [config, deployment]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--expected-previous', required=True)
    args = parser.parse_args()
    plan = stage(args.release, args.out / 'staged')
    spec = importlib.util.spec_from_file_location('gke_rollout', REPO / 'scripts/gke/rollout.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    current = json.loads(module.kubectl('get', 'deployment', 'austin', '-o', 'json'))
    desired = target(plan, current, args.expected_previous)
    publish(args.out / 'staged', 'gs://ac215-furcast/' + plan['artifact_prefix'])
    manifest = args.out / 'manifest.json'
    manifest.write_text(json.dumps(desired, indent=2))
    result = module.rollout(manifest, args.out / 'rollout')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
