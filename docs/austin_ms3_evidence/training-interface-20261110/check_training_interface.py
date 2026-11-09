"""Read-only Austin input probe; never a training path-switch implementation.

Use the existing PR environment. No estimator is fitted and no model is loaded.
Temporary data_io bindings exercise its unchanged C loader, then are restored.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
import warnings

import numpy as np
from scipy import sparse
from sklearn.exceptions import InconsistentVersionWarning

from los_cox import data_io
from los_cox_data.furcast_data import AAC_FEATURES


REPO = Path(__file__).resolve().parents[3]
C_FILES = ['intake_features.csv', 'labels_and_splits.csv', 'feature_names.json',
           'train_fitted_preprocessor.joblib', 'audit.json',
           *[f'{prefix}_{split}.{ext}' for split in ('train', 'validation', 'test')
             for prefix, ext in [('X', 'npz'), ('labels', 'csv')]]]


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def fingerprints(root):
    return {p.name: {'size': p.stat().st_size, 'sha256': digest(p)}
            for p in sorted(root.iterdir()) if p.is_file()}


def verify_known_version(role, root, inventory):
    if role == 'current':
        config = json.loads((REPO / 'src/data-processor/austin_los/configs/ms3_merged_v1.json').read_text())
        expected = config['input_files']['frozen']
        if set(inventory) != set(expected):
            raise ValueError('Current files differ from the frozen inventory')
    else:
        expected = json.loads((root / 'artifact_manifest.json').read_text())['files']
        if set(inventory) != set(expected) | {'artifact_manifest.json'}:
            raise ValueError('Files differ from the artifact manifest')
    for name, item in expected.items():
        if (root / name).is_symlink() or any(inventory[name][k] != item[k] for k in ('size', 'sha256')):
            raise ValueError(f'Input fingerprint mismatch: {role}/{name}')


def inspect(role, root):
    root = root.resolve()
    started = time.monotonic()
    before = fingerprints(root)
    verify_known_version(role, root, before)
    result = {'role': role, 'input': str(root), 'fingerprints': before,
              'missing_C_files': sorted(set(C_FILES) - set(before))}
    previous = data_io.SRC, data_io.FEATURES
    result['binding'] = ('existing_default_resolver' if previous[0] == root else
                         'temporary_process_only_probe_override_not_a_training_option')
    data_io.SRC, data_io.FEATURES = root, root / 'intake_features.csv'
    try:
        if role == 'legacy':
            # B-layer successful read is reused from the already passed fresh-cache
            # recovery. Verify that both reader source and all data bytes still match.
            evidence = json.loads((REPO / 'docs/austin_ms3_evidence/schema-alignment-20261110/empty-cache-recovery.json').read_text())
            for name, item in evidence['file_comparison'].items():
                if before[name]['sha256'] != item['sha256'] or before[name]['size'] != item['size']:
                    raise ValueError('Legacy differs from its successful B-reader recovery')
            for name, expected in evidence['reader_code_sha256'].items():
                if digest(REPO / name) != expected:
                    raise ValueError('B reader source changed since recovery evidence')
            result['B_read_validation'] = {'method': 'reused_real_empty_cache_reader_success',
                'reader': evidence['reader_result']['actual_reader'],
                'episode_rows': evidence['reader_result']['episode_rows'],
                'exit_code': evidence['reader']['exit_code'], 'data_and_reader_hashes_still_match': True}
            try:
                data_io.load_train_validation()
            except FileNotFoundError as error:
                if Path(error.filename) != root / 'feature_names.json':
                    raise
                result['C_read_validation'] = {'status': 'expected_rejection',
                    'exception': type(error).__name__, 'missing_file': 'feature_names.json',
                    'reason': 'Independent B tables are not a split/matrix/preprocessor bundle'}
            else:
                raise AssertionError('Legacy B target unexpectedly passed the C loader')
        else:
            # EDA uses the repository's artifact loader, which resolves historical
            # pickle module names. Direct joblib.load is not its public contract.
            from los_cox.artifacts import load_artifact

            values = data_io.load_train_validation()
            names = json.loads((root / 'feature_names.json').read_text())
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                processor = load_artifact(root / 'train_fitted_preprocessor.joblib')
            if any(issubclass(item.category, InconsistentVersionWarning) for item in caught):
                raise ValueError('Preprocessor sklearn version differs from this environment')
            if processor.get_feature_names_out().tolist() != names:
                raise ValueError('Preprocessor output names/order differ from the matrix bundle')
            splits = {}
            for split, (matrix, labels, raw) in zip(('train', 'validation'), values):
                if not np.isfinite(matrix).all() or not labels.event_type.isin([0, 1, 2]).all() or not labels.time.gt(0).all():
                    raise ValueError('Non-finite matrix or invalid event/time domain')
                transformed = sparse.csr_matrix(processor.transform(raw[AAC_FEATURES]))
                difference = transformed - sparse.csr_matrix(matrix)
                error = float(np.abs(difference.data).max()) if difference.nnz else 0.0
                if not np.isfinite(error) or error > 1e-12:
                    raise ValueError('Companion preprocessor does not reproduce stored matrix values')
                splits[split] = {'rows': len(labels), 'matrix_shape': list(matrix.shape),
                    'matrix_dtype': str(matrix.dtype),
                    'label_dtypes': {k: str(labels[k].dtype) for k in labels.columns},
                    'event_counts': {str(k): int(v) for k, v in labels.event_type.value_counts().items()},
                    'feature_label_join_one_to_one': True, 'all_matrix_values_finite': True,
                    'companion_transform_all_rows_maximum_absolute_error': error}
            result['C_read_validation'] = {'status': 'passed',
                'reader': 'los_cox.data_io.load_train_validation', 'splits': splits,
                'companion_preprocessor_sha256': before['train_fitted_preprocessor.joblib']['sha256'],
                'companion_feature_names_sha256': before['feature_names.json']['sha256'],
                'companion_output_names_and_order_match': True,
                'artifact_reader': 'los_cox.artifacts.load_artifact',
                'preprocessor_fit_called': False, 'preprocessor_transform_only': True,
                'test_rows_loaded_or_scored': False,
                'test_files_hashed_only': True,
                'warnings': [str(item.message) for item in caught]}
    finally:
        data_io.SRC, data_io.FEATURES = previous
    result['inputs_unchanged_after'] = before == fingerprints(root)
    if not result['inputs_unchanged_after']:
        raise ValueError('Probe changed source artifacts')
    result['wall_seconds'] = round(time.monotonic() - started, 3)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--current', type=Path, required=True)
    parser.add_argument('--legacy', type=Path, required=True)
    parser.add_argument('--review', type=Path)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    # Receipt may not overwrite any input, committed code, or existing report.
    roots = [p.resolve() for p in (args.current, args.legacy, args.review) if p]
    output = args.report.resolve()
    if output.exists() or output.is_relative_to(REPO) or any(output.is_relative_to(p) for p in roots):
        raise ValueError('Report must be a new external file outside source/input directories')
    result = {'status': 'passed', 'initial_default_SRC': str(data_io.SRC),
        'scope': 'C loader/paired-transformer read checks; B success evidence reused',
        'source_files_sha256': {name: digest(REPO / name) for name in [
            'src/model-training/austin_los/data_io.py', 'src/model-training/austin_los/paths.py',
            'src/model-training/austin_los/scripts/train_baselines.py',
            'src/data-processor/austin_los/train_only_preprocessing.py']},
        'model_fit_or_prediction_executed': False, 'training_code_modified': False}
    result['profiles'] = [inspect('current', args.current), inspect('legacy', args.legacy)]
    if args.review:
        result['profiles'].append(inspect('review', args.review))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'profiles': [
        {'role': p['role'], 'C_read_status': p['C_read_validation']['status'],
         'inputs_unchanged': p['inputs_unchanged_after']} for p in result['profiles']],
        'model_fit_or_prediction_executed': False}, indent=2))


if __name__ == '__main__':
    main()
