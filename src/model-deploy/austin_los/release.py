"""Austin release integrity + real loader smoke test. Phase A never deploys."""
import hashlib
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[3]
FILES = ('model.joblib', 'preprocessor.joblib', 'schema.json', 'fit_provenance.json')


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_release(path):
    path = Path(path)
    release = json.loads(path.read_text())
    if set(release['models']) != {'cox_cs', 'lgbm'}:
        raise ValueError('Both Austin models required')
    models = {}
    for name, spec in release['models'].items():
        directory = (path.parent / spec['directory']).resolve()
        if set(spec['sha256']) != set(FILES):
            raise ValueError('Incomplete artifact manifest')
        for file, digest in spec['sha256'].items():
            if sha256(directory / file) != digest:
                raise ValueError(f'Artifact checksum mismatch: {name}/{file}')
        models[name] = directory
    return release, models


def smoke(models):
    # Use the real HTTP service's predictor and schema checks, not a mock model.
    sys.path.insert(0, str(REPO / 'src/deploy/cloud-run/austin'))
    from artifacts import read_adoption_model
    from server import make_predictor
    from los_cox.artifacts import load_artifact
    from los_cox_deploy.prediction_schema import PredictionInput
    cox = Path(models['cox_cs'])
    prep = load_artifact(cox / 'preprocessor.joblib')
    model = load_artifact(cox / 'model.joblib')
    schema = json.loads((cox / 'schema.json').read_text())
    if schema['preprocessor']['sha256'] != sha256(cox / 'preprocessor.joblib'):
        raise ValueError('Cox preprocessor checksum mismatch')
    if list(prep.get_feature_names_out()) != schema['feature_names']:
        raise ValueError('Cox feature order mismatch')
    predictor = make_predictor((prep, getattr(model, 'model', model)), read_adoption_model(Path(models['lgbm'])))
    sample = json.loads((REPO / 'src/deploy/cloud-run/austin/sample_request.json').read_text())
    for day in (0, 30, 60):
        predictor(PredictionInput.model_validate({**sample, 'days_in_shelter': day})).model_dump(mode='json')
    return {'passed': True, 'prediction_days': [0, 30, 60]}


def dry_run(path):
    release, models = verify_release(path)
    return {'status': 'dry_run_verified', 'production_deployed': False,
            'eligible_for_deployment': release['gate']['eligible_for_deployment'] and not release['simulated'] and release.get('evaluation_purpose') != 'historical-replay',
            'smoke': smoke(models), 'pending': 'GKE rollout, runtime version attestation and rollback'}


def evaluate(current, models, out, *, metadata, incumbent_path=None, before_score=None, tolerance=1e-10,
             bootstrap_repeats=200):
    """Prepare a complete candidate release; never modify a deployed pointer."""
    import pandas as pd
    from los_cox.promotion import gate, score, check_fit_overlap, paired_brier_uncertainty
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    simulated = metadata['simulated']
    replay = metadata.get('evaluation_purpose') == 'historical-replay'
    labels = pd.read_csv(Path(current) / 'labels_test.csv', dtype={'animal_id': str})
    compatibility = smoke(models)
    check_fit_overlap(models, labels)
    old_models = None
    if incumbent_path:
        old, old_models = verify_release(incumbent_path)
        if old.get('evaluation_purpose') == 'historical-replay' and not replay:
            raise ValueError('Historical replay cannot authorize real promotion')
        if old['simulated'] and not simulated:
            raise ValueError('Simulated incumbent cannot authorize real promotion')
        if not (replay and old.get('historical_reference')) and not old.get('baseline_verified', False) and not old.get('gate', {}).get('eligible_for_deployment', False):
            raise ValueError('Incumbent must be explicitly verified or approved')
        smoke(old_models)
        check_fit_overlap(old_models, labels, **({'allow_incomplete': True} if replay and old.get('historical_reference') else {}))
        import shutil
        import os
        snapshot = out / 'comparison-incumbent'
        snapshot.mkdir()
        for name, directory in old_models.items():
            shutil.copytree(directory, snapshot / name)
        copied = {**old, 'original_manifest_sha256': sha256(incumbent_path),
                  'models': {name: {**old['models'][name], 'directory': name} for name in old_models}}
        (snapshot / 'release.json').write_text(json.dumps(copied, indent=2))
        old_models = {name: snapshot / name for name in old_models}
    if before_score:
        before_score()
    candidate = score(current, models, **({'allow_historical': True} if replay else {}))
    incumbent = score(current, old_models, **({'allow_historical': True} if replay else {})) if old_models else None
    decision = gate(candidate, incumbent, compatible=True, simulated=simulated, tolerance=tolerance)
    if old_models:
        uncertainty = paired_brier_uncertainty(current, models, old_models,
            repeats=bootstrap_repeats, seed=metadata.get('config', {}).get('seed', 42))
        if not uncertainty['passed']:
            decision['reasons'].append('d0 Brier improvement not supported by paired bootstrap')
            decision.update(policy_passed=False, eligible_for_deployment=False)
        (out / 'uncertainty.json').write_text(json.dumps(uncertainty, indent=2, allow_nan=False))
    if replay:
        decision.update(eligible_for_deployment=False, evaluation_purpose='historical-replay')
        decision['reasons'].append('Historical replay is not independent promotion evidence')
    for name, content in [('metrics.json', {'candidate': candidate, 'incumbent': incumbent}), ('gate.json', decision)]:
        (out / name).write_text(json.dumps(content, indent=2, allow_nan=False))
    import os
    release = {**metadata, 'status': 'validated' if decision['eligible_for_deployment'] else 'rejected',
               'compatibility': compatibility, 'gate': decision,
               'models': {name: {'directory': os.path.relpath(directory, out),
                                'sha256': {file: sha256(directory / file) for file in FILES}}
                          for name, directory in models.items()}}
    (out / 'release.json').write_text(json.dumps(release, indent=2, allow_nan=False, default=str))
    deployment = dry_run(out / 'release.json')
    (out / 'deployment-plan.json').write_text(json.dumps({**deployment,
        'release_sha256': sha256(out / 'release.json'),
        'required_runtime_files': list(FILES), 'target': 'future existing Austin GKE service',
        'requires': ['pinned image digest', 'expected previous deployed release', 'readiness and model hashes',
                     'prediction smoke', 'rollback to previous release on failure']}, indent=2))
    return decision, deployment, compatibility


def main(argv=None):
    import argparse
    import shutil
    from los_cox_data.batches import reserve
    from los_cox_deploy.storage import claim_batch, restore
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--incumbent-uri', default='')
    parser.add_argument('--state-uri', default='')
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args(argv)
    metadata = json.loads((args.prepared / 'preparation.json').read_text())
    config = json.loads(args.config.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(args.candidate, args.out / 'candidate')
    models = {name: args.out / 'candidate' / name / 'local' for name in ('cox_cs', 'lgbm')}
    incumbent = None
    if args.incumbent_uri:
        restore(args.incumbent_uri, args.out / 'incumbent')
        incumbent = args.out / 'incumbent/release.json'
    real_promotion = not metadata['simulated'] and metadata.get('evaluation_purpose') != 'historical-replay'
    if real_promotion and not args.state_uri:
        raise ValueError('Real pipeline requires durable state-uri for the batch reservation')
    def before_score():
        if real_promotion:
            claim_batch(args.state_uri, metadata['batch_id'], args.run_id)
    decision, _, _ = evaluate(args.prepared / 'current', models, args.out,
        metadata={**metadata, 'run_id': args.run_id, 'config': config}, incumbent_path=incumbent,
        before_score=before_score, tolerance=config['policy']['comparison_tolerance'],
        bootstrap_repeats=config['policy'].get('bootstrap_repeats', 200))
    # Rejection is a valid result artifact: the next stage archives it, not deploys it.
    print(json.dumps(decision))


if __name__ == '__main__':
    main()
