"""Package audited release artifacts for historical comparison only; never attest production."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import pandas as pd
import yaml

from los_cox.artifacts import load_artifact
from los_cox.retrain import animal_token
from los_cox_deploy.release import FILES, REPO, sha256, smoke


def package(audit_dir, out):
    audit_dir, out = Path(audit_dir), Path(out)
    audit = json.loads((audit_dir / 'audit.json').read_text())
    production = json.loads((REPO / 'docs/evidence/ms4/austin_final/production.json').read_text())
    historical = production['historical_release_record']
    for relative, spec in audit['files'].items():
        if sha256(audit_dir / relative) != spec['sha256']:
            raise ValueError(f'Audit file changed: {relative}')
    commit = historical['source_commit']
    for pointer in ('product_v1', 'austin_current_competing'):
        original = subprocess.check_output(['git', 'show', f'{commit}:results/austin_los/{pointer}.dvc'], cwd=REPO, text=True)
        digest = yaml.safe_load(original)['outs'][0]['md5']
        if not audit['files'][f'dvc/{pointer}.dvc.json']['uri'].endswith(digest[:2] + '/' + digest[2:]):
            raise ValueError('Historical commit and downloaded DVC pointer differ')
    expected = historical['artifact_hashes']
    for file in ('model.joblib', 'preprocessor.joblib', 'schema.json'):
        if sha256(audit_dir / 'lgbm' / file) != expected[{'model.joblib': 'lgbm_model_joblib_sha256', 'preprocessor.joblib': 'lgbm_preprocessor_sha256', 'schema.json': 'lgbm_schema_sha256'}[file]]:
            raise ValueError('LightGBM differs from historical release')
    for file, key in [('model.joblib', 'cox_M1_joblib_md5'), ('preprocessor.joblib', 'cox_preprocessor_md5')]:
        if hashlib.md5((audit_dir / 'cox' / file).read_bytes()).hexdigest() != expected[key]:
            raise ValueError('Cox differs from historical release')
    out.mkdir(parents=True, exist_ok=False)
    models = {}
    for name, source, dataset in [('cox_cs', 'cox', 'current_competing'), ('lgbm', 'lgbm', 'combined_competing')]:
        directory = out / name
        shutil.copytree(audit_dir / source, directory)
        if name == 'cox_cs':
            prep = load_artifact(directory / 'preprocessor.joblib')
            (directory / 'schema.json').write_text(json.dumps({'model': 'cox_cs',
                'feature_names': list(prep.get_feature_names_out()),
                'preprocessor': {'sha256': sha256(directory / 'preprocessor.joblib')},
                'origin': 'reconstructed wrapper for historical DVC M1; no model refit'}))
        data_dir = audit_dir / 'data' / dataset
        manifest = json.loads((data_dir / 'manifest.json').read_text())
        animals = set()
        for split in ('train', 'validation'):
            path = data_dir / f'labels_{split}.csv'
            if hashlib.md5(path.read_bytes()).hexdigest() != manifest['files'][path.name]['md5']:
                raise ValueError('Training membership differs from published manifest')
            animals.update(animal_token(value) for value in pd.read_csv(path, dtype={'animal_id': str}).animal_id)
        (directory / 'fit_provenance.json').write_text(json.dumps({'complete': False,
            'evidence': 'published v1 train/validation membership; conservative inclusion of all legacy rows',
            'limitation': 'historical release association, not runtime attestation or verified cross-system identity',
            'train_validation_animal_sha256': sorted(animals)}))
        models[name] = directory
    report = {'simulated': False, 'evaluation_purpose': 'historical-replay',
        'historical_reference': True, 'baseline_verified': False, 'runtime_bytes_attested': False,
        'historical_release_commit': commit, 'historical_revision': historical['revision'],
        'audit_sha256': sha256(audit_dir / 'audit.json'), 'compatibility': smoke(models),
        'models': {name: {'directory': name, 'sha256': {file: sha256(directory / file) for file in FILES}}
                   for name, directory in models.items()}}
    (out / 'release.json').write_text(json.dumps(report, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-dir', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    package(args.audit_dir, args.out)
    print(json.dumps({'historical_reference': str(args.out / 'release.json'), 'production_verified': False}))


if __name__ == '__main__':
    main()
