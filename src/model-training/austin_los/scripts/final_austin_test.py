"""Freeze validation-selected artifacts, then score each selected family once.

No fitting, tuning, promotion, deployment, or unselected-checkpoint test scoring.
An exclusive canonical ledger is claimed before test file hashing/downloading.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd
from scipy import sparse
import yaml

from los_cox.artifacts import load_artifact
from los_cox.data import Split, assert_disjoint, filter_legacy
from los_cox.data_io import load_split
from los_cox.evaluate import evaluate_detailed
from los_cox.final_test_contract import claim_once, validate_selection, verify_artifacts
from los_cox.landmark import EXTRA_FEATURES
from los_cox.scripts.cox_final_eval import evaluate_cox_model
from los_cox.scripts.recalibrate_cox_baseline import digest, write_json
from los_cox_data.furcast_data import AAC_FEATURES

FILES = ('model_file', 'preprocessor_file', 'feature_names_file', 'schema_file')
SAFE_INPUTS = ('manifest.json', 'X_train.npz', 'labels_train.csv', 'intake_features.csv',
               'feature_names.json', 'train_fitted_preprocessor.joblib', 'labels_validation.csv')
TEST_INPUTS = ('X_test.npz', 'labels_test.csv')


def source_commit():
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()


def artifact_spec(directory, data_dir, model_name, expected_model_sha, n_features):
    manifest = json.loads((data_dir / 'manifest.json').read_text())
    names_path = data_dir / 'feature_names.json'
    spec = {'model_name': model_name, 'model_file': str((directory / 'model.joblib').resolve()),
            'preprocessor_file': str((directory / 'preprocessor.joblib').resolve()),
            'schema_file': str((directory / 'schema.json').resolve()),
            'feature_names_file': str(names_path.resolve()), 'data_dir': str(data_dir.resolve()),
            'data_uri': manifest['uri'], 'data_dvc_md5': manifest['dvc_md5'],
            'n_encoded_features': n_features, 'feature_names': json.loads(names_path.read_text()),
            'manifest_sha256': digest(data_dir / 'manifest.json'),
            'expected_test_files_from_published_manifest': {name: manifest['files'][name] for name in TEST_INPUTS},
            'train_reference_policy': 'original current train' if n_features == 86 else 'combined train legacy >=2020',
            'legacy_min_year': None if n_features == 86 else 2020}
    spec['hashes'] = {key: digest(spec[key]) for key in FILES}
    if spec['hashes']['model_file'] != expected_model_sha:
        raise ValueError(f'{model_name}: checkpoint is not the validated artifact')
    source_prep = data_dir / 'train_fitted_preprocessor.joblib'
    if digest(source_prep) != spec['hashes']['preprocessor_file']:
        raise ValueError('Model preprocessor differs from the exact published bundle')
    spec['frozen_safe_input_hashes'] = {}
    for name in SAFE_INPUTS[1:]:
        expected = manifest['files'][name]
        if (data_dir / name).stat().st_size != expected['size'] or digest(data_dir / name, 'md5') != expected['md5']:
            raise ValueError(f'Published training input differs: {name}')
        spec['frozen_safe_input_hashes'][name] = digest(data_dir / name)
    return spec


def freeze(args):
    if args.selection.exists():
        raise FileExistsError('Selection is already frozen; preserve it')
    result = json.loads(args.validation_result.read_text())
    audit = json.loads(args.prior_test_audit.read_text())
    if result['code_commit'] != source_commit() or result['test_read_or_scored']:
        raise ValueError('Validation selection version is not the current pinned code')
    if audit.get('status') != 'completed_no_prior_final_test_evidence_found_in_audited_scope':
        raise ValueError('A completed prior-test audit is required; preserve existing scores if found')
    chosen = result['decision']['selected']
    cox_dir = Path(result['recent_model_directory']) if chosen == 'recent_full_refit' else args.reference_model_dir
    cox_sha = result['recent_model_sha256'] if chosen == 'recent_full_refit' else result['reference_model_sha256']
    config = yaml.safe_load((args.lgbm_model_dir / 'config.yaml').read_text())
    if config.get('censoring_weighting') != 'none' or config['legacy_min_year'] != 2020:
        raise ValueError('Final LightGBM must be the validated unweighted baseline')
    baseline = json.loads(args.baseline_evidence.read_text())
    lgbm_sha = baseline['artifacts']['baseline']['model.joblib']['sha256']
    specs = {'cox': artifact_spec(cox_dir, args.current_data_dir, chosen, cox_sha, 86),
             'lgbm': artifact_spec(args.lgbm_model_dir, args.combined_data_dir, 'unweighted_baseline', lgbm_sha, 90)}
    specs['cox']['training_code_commit'] = result['code_commit'] if chosen == 'recent_full_refit' else yaml.safe_load(
        (args.reference_model_dir / 'config.yaml').read_text())['git_sha']
    specs['lgbm']['training_code_commit'] = config['git_sha']
    test_identity = specs['cox']['expected_test_files_from_published_manifest']['labels_test.csv']['md5']
    if test_identity != specs['lgbm']['expected_test_files_from_published_manifest']['labels_test.csv']['md5']:
        raise ValueError('Cox and LightGBM do not identify the same frozen test label version')
    common_git = Path(subprocess.check_output(['git', 'rev-parse', '--git-common-dir'], text=True).strip()).resolve()
    # Shared across this repository's branches/worktrees and selection locations.
    # Never tracked, pushed, or stored in a data/model production namespace.
    ledger = common_git / 'furcast-final-test' / test_identity
    if ledger.exists():
        raise FileExistsError('A final-test ledger already exists; do not freeze another selection')
    selection = {'status': 'frozen_before_test', 'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
                 'code_commit': source_commit(), 'models': specs, 'test_ledger_root': str(ledger.resolve()),
                 'validation_result_sha256': digest(args.validation_result),
                 'prior_test_audit_sha256': digest(args.prior_test_audit),
                 'prior_test_audit': audit,
                 'selection_reason': result['decision'],
                 'metrics_policy': 'd0/d30; Cox served median/exceed/C-index/bounds; LGBM horizon30 Brier/AUC/BSS/CITL. Scored-split G; training-reference C-index and BSS null.',
                 'no_test_based_tuning': True, 'online_model_changed': False}
    for kind in specs:
        verify_artifacts(validate_selection(selection, kind))
    args.selection.parent.mkdir(parents=True, exist_ok=True)
    with args.selection.open('x') as stream:
        json.dump(selection, stream, indent=2); stream.write('\n')
    print(json.dumps({'selection': str(args.selection), 'sha256': digest(args.selection),
                      'cox': chosen, 'lgbm': 'unweighted_baseline', 'test_targets_read': False}, indent=2))


def restore_test_files(spec):
    """Called only after freeze and intent. Never fetches the mixed master table."""
    root = Path(spec['data_dir'])
    if digest(root / 'manifest.json') != spec['manifest_sha256']:
        raise ValueError('Published manifest changed after selection')
    client = None
    for name in TEST_INPUTS:
        target = root / name
        expected = spec['expected_test_files_from_published_manifest'][name]
        if not target.exists():
            from google.cloud import storage
            if client is None:
                client = storage.Client(project='ac215-508611')
            bucket, prefix = spec['data_uri'][5:].split('/', 1)
            client.bucket(bucket).blob(prefix.rstrip('/') + '/' + name).download_to_filename(target)
        if target.stat().st_size != expected['size'] or digest(target, 'md5') != expected['md5']:
            raise ValueError(f'Frozen held-out input mismatch: {name}; do not substitute another version')
    return {name: {'sha256': digest(root / name), 'md5': digest(root / name, 'md5'),
                   'size': (root / name).stat().st_size} for name in TEST_INPUTS}


def score(args):
    selection = json.loads(args.selection.read_text())
    spec = validate_selection(selection, args.kind)
    if selection['code_commit'] != source_commit():
        raise ValueError('Run the pinned selection code commit; do not silently change evaluation code')
    verify_artifacts(spec)
    ledger = Path(selection['test_ledger_root']) / args.kind
    claim_once(ledger, digest(args.selection), args.kind, spec['hashes']['model_file'])
    # This point is intentionally before every test target read/hash/download.
    try:
        root = Path(spec['data_dir'])
        for name, expected_sha in spec['frozen_safe_input_hashes'].items():
            if digest(root / name) != expected_sha:
                raise ValueError('Frozen non-test input changed: ' + name)
        test_hashes = restore_test_files(spec)
        root = Path(spec['data_dir']); names = spec['feature_names']
        train = Split(*load_split('train', src=root), feature_names=names)
        test = Split(*load_split('test', src=root), feature_names=names)
        assert_disjoint({'original_train': train, 'test': test})
        validation_ids = pd.read_csv(root / 'labels_validation.csv', usecols=['episode_id', 'animal_id'])
        for column in ('episode_id', 'animal_id'):
            if set(validation_ids[column].astype(str)) & set(test.labels[column].astype(str)):
                raise ValueError('Frozen validation/test overlap; preserve the versions and report the conflict')
        processor = load_artifact(spec['preprocessor_file'])
        model = load_artifact(spec['model_file'])
        if args.kind == 'cox':
            model = model.model if not hasattr(model, 'm_adopt') and hasattr(model, 'model') else model
        else:
            train, filter_stats = filter_legacy(train, 2020)
            if len(train) != 63065 or list(model.feature_names_) != names + list(EXTRA_FEATURES):
                raise ValueError('LightGBM training reference or 90+2 feature order differs')
            if model.params.get('censoring_weighting', 'none') != 'none':
                raise ValueError('The selected LightGBM is not the unweighted baseline')
            raw = test.raw.loc[:, AAC_FEATURES].where(test.raw.loc[:, AAC_FEATURES].notna(), np.nan)
            encoded = processor.transform(raw)
            encoded = encoded.toarray() if sparse.issparse(encoded) else np.asarray(encoded)
            if list(processor.get_feature_names_out()) != names or not np.allclose(encoded, test.X, rtol=1e-10, atol=1e-10):
                raise ValueError('Held-out raw transform differs from the paired 90-column matrix')
        write_json(ledger / 'score_started.json', {'selected_model_sha256': spec['hashes']['model_file'],
                    'selection_sha256': digest(args.selection), 'started_at_utc': datetime.now(timezone.utc).isoformat(),
                    'one_selected_version_only': True, 'train_reference_rows': len(train), 'test_rows': len(test)})
        if args.kind == 'cox':
            output = evaluate_cox_model(model, processor, test, train, ledger / 'evaluation', split_name='test')
        else:
            metrics, extras = evaluate_detailed(model, test, train, horizon_days=30, landmarks=(0, 30), rmst_tau=180)
            primary = float(np.mean([metrics[f'd{d}/brier_adopt_30d'] for d in (0, 30)]))
            output = {'status': 'evaluated', 'split_name': 'test', 'metrics': metrics,
                      'mean_ipcw_brier': primary, 'train_reference_rows': len(train),
                      'train_reference_filter': filter_stats, 'feature_count': 92,
                      'preprocessor_matrix_parity': True, 'undefined_metric_keys_omitted': True}
            for d, table in extras['landmark_calibration'].items():
                table.to_csv(ledger / f'calibration_d{d}.csv', index=False)
        result = {'status': 'completed_once', 'kind': args.kind, 'selection_sha256': digest(args.selection),
                  'source_commit': source_commit(), 'model_name': spec['model_name'], 'artifact_hashes': spec['hashes'],
                  'data_dvc_md5': spec['data_dvc_md5'], 'test_files': test_hashes,
                  'frozen_safe_inputs_reverified_before_test_open': True,
                  'train_reference_rows': len(train), 'test_rows': len(test), 'evaluation': output,
                  'completed_at_utc': datetime.now(timezone.utc).isoformat(), 'test_used_for_selection': False,
                  'online_model_changed': False, 'individual_predictions_written': False}
        write_json(ledger / 'result.json', result)
        write_json(ledger / 'done.json', {'status': 'completed_once', 'result_sha256': digest(ledger / 'result.json')})
        print(json.dumps({'kind': args.kind, 'status': 'completed_once', 'rows': len(test),
                          'result': str(ledger / 'result.json')}, indent=2))
    except Exception as error:
        write_json(ledger / 'failed.json', {'status': 'consumed_failed_attempt', 'error_type': type(error).__name__,
                    'error': str(error), 'score_started': (ledger / 'score_started.json').exists(),
                    'do_not_automatically_rescore_or_change_selection': True})
        raise


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    f = sub.add_parser('freeze')
    for name in ('selection', 'validation-result', 'prior-test-audit', 'reference-model-dir',
                 'lgbm-model-dir', 'current-data-dir', 'combined-data-dir', 'baseline-evidence'):
        f.add_argument('--' + name, type=Path, required=True)
    s = sub.add_parser('score')
    s.add_argument('--selection', type=Path, required=True)
    s.add_argument('--kind', choices=('cox', 'lgbm'), required=True)
    args = p.parse_args(argv)
    freeze(args) if args.command == 'freeze' else score(args)


if __name__ == '__main__':
    main()
