"""Read-only audit of a trusted local Austin preprocessor; never fits or reads test data.

Run with --preprocessor PATH and either --input-json PATH (one raw intake object)
or --data-dir PATH (a validation row plus its saved matrix). Joblib files must
come from a trusted project artifact. This inspects the supplied artifact, not
the deployed service or model accuracy. No credentials or network are needed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from scipy import sparse

from los_cox.artifacts import load_artifact
from los_cox_data.furcast_data import AAC_FEATURES


def _json_value(value):
    if isinstance(value, np.ndarray):
        return [_json_value(item) for item in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _dense(matrix):
    result = matrix.toarray() if sparse.issparse(matrix) else np.asarray(matrix)
    result = np.asarray(result, dtype=float)
    if result.ndim != 2 or not np.isfinite(result).all():
        raise ValueError('Preprocessor output must be a finite two-dimensional matrix')
    return result


def raw_frame(record):
    """Match current serving's None -> NaN conversion without choosing new policy."""
    missing = set(AAC_FEATURES) - set(record)
    if missing:
        raise ValueError(f'Missing raw intake fields: {sorted(missing)}')
    frame = pd.DataFrame([{name: record[name] for name in AAC_FEATURES}])
    return frame.where(frame.notna(), np.nan)


def inspect_preprocessor(preprocessor, record):
    """Probe four distinct inputs per category using transform only."""
    frame = raw_frame(record)
    names = list(preprocessor.get_feature_names_out())
    baseline = _dense(preprocessor.transform(frame))[0]
    categorical = preprocessor.named_transformers_['cat']
    imputer = categorical.named_steps['impute']
    encoder = categorical.named_steps['encode']
    columns = next(list(columns) for name, _, columns in preprocessor.transformers_ if name == 'cat')
    encoded_names = list(encoder.get_feature_names_out(columns))
    category_slice = preprocessor.output_indices_['cat']
    if len(encoded_names) != category_slice.stop - category_slice.start:
        raise ValueError('Categorical output indices do not match encoded feature names')
    infrequent = getattr(encoder, 'infrequent_categories_', [None] * len(columns))
    categories, probes = {}, {}
    for index, column in enumerate(columns):
        known = set(encoder.categories_[index].tolist())
        unseen = '__AUDIT_UNSEEN__'
        while unseen in known:
            unseen += '_'
        block = [category_slice.start + j for j, name in enumerate(encoded_names)
                 if name.startswith(column + '_')]
        if not block:
            raise ValueError(f'Cannot identify encoded block for {column}')
        categories[column] = {
            'imputer_statistic': imputer.statistics_[index],
            'seen_categories': encoder.categories_[index],
            'infrequent_categories': infrequent[index],
            'encoded_feature_names': [names[j] for j in block],
        }
        variants = {}
        for label, value in [('null', None), ('missing_marker', '__MISSING__'),
                             ('unknown_literal', 'Unknown'), ('unseen', unseen)]:
            probe = frame.copy()
            probe[column] = np.nan if value is None else value
            transformed = _dense(preprocessor.transform(probe))[0]
            imputed = imputer.transform(probe[columns])[0, index]
            changed = np.flatnonzero(~np.isclose(transformed, baseline, rtol=1e-12, atol=1e-12))
            nonzero = [j for j in block if abs(transformed[j]) > 1e-12]
            variants[label] = {
                'input': value, 'after_imputation': imputed,
                'seen_after_imputation': imputed in known,
                'block_all_zero': not nonzero,
                'active_features': {names[j]: transformed[j] for j in nonzero},
                'changed_feature_names': [names[j] for j in changed],
                'changed_outside_column': [names[j] for j in changed if j not in block],
            }
        probes[column] = variants
    return _json_value({
        'sklearn_version': sklearn.__version__, 'n_features': len(names),
        'feature_names': names,
        'imputer': {'strategy': imputer.strategy, 'missing_values': imputer.missing_values},
        'encoder': {'handle_unknown': encoder.handle_unknown,
                    'min_frequency': encoder.min_frequency,
                    'max_categories': encoder.max_categories},
        'categories': categories, 'probes': probes,
    })


def validation_input(directory, row):
    """Read validation membership/order only; do not open test or master labels."""
    directory = Path(directory)
    labels = pd.read_csv(directory / 'labels_validation.csv', usecols=['episode_id', 'matrix_row'],
                         dtype={'episode_id': str})
    if row < 0 or row >= len(labels):
        raise ValueError('validation-row is outside the validation matrix')
    if (labels.episode_id.duplicated().any() or labels.matrix_row.duplicated().any()
            or not np.array_equal(np.sort(labels.matrix_row), np.arange(len(labels)))):
        raise ValueError('Validation labels must have unique episodes and contiguous matrix_row')
    episode = labels.loc[labels.matrix_row.eq(row), 'episode_id'].item()
    features = pd.read_csv(directory / 'intake_features.csv', usecols=['episode_id', *AAC_FEATURES],
                           dtype={'episode_id': str})
    match = features.loc[features.episode_id.eq(episode), AAC_FEATURES]
    if len(match) != 1:
        raise ValueError('Expected exactly one raw row for the validation episode')
    matrix = sparse.load_npz(directory / 'X_validation.npz')
    if matrix.shape[0] != len(labels):
        raise ValueError('Validation matrix and membership row counts differ')
    return match.iloc[0].to_dict(), _dense(matrix[row]), row


def audit_artifact(path, record, *, schema_path=None, feature_names_path=None):
    """Inspect a local artifact and optionally verify its paired feature contract."""
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    # Verify the schema hash BEFORE loading executable pickle content.
    schema = json.loads(Path(schema_path).read_text()) if schema_path else None
    if schema is not None and digest != schema['preprocessor']['sha256']:
        raise ValueError('Preprocessor SHA-256 differs from supplied schema')
    preprocessor = load_artifact(path)
    report = inspect_preprocessor(preprocessor, record)
    if schema is not None and report['feature_names'] != schema['feature_names']:
        raise ValueError('Preprocessor feature order differs from supplied schema')
    if feature_names_path:
        names = json.loads(Path(feature_names_path).read_text())
        if report['feature_names'] != names:
            raise ValueError('Preprocessor feature order differs from feature_names.json')
    report.update(
        artifact={'path': str(path.resolve()), 'sha256': digest,
                  'schema_verified': schema is not None,
                  'feature_names_verified': bool(feature_names_path)},
        evidence_scope='supplied_local_preprocessor_inspected',
        limitations=[
            'Does not establish which artifact is currently deployed.',
            'Does not load a model, assess accuracy, refit preprocessing, or change serving behavior.',
            'Unknown literals and missing markers remain distinct; no category policy is inferred from dimensions alone.',
        ],
    )
    return report, preprocessor


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preprocessor', required=True, type=Path)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--input-json', type=Path, help='One intake object with all eight model inputs')
    inputs.add_argument('--data-dir', type=Path, help='Prepared bundle; inspect validation only')
    parser.add_argument('--validation-row', type=int, default=0)
    parser.add_argument('--schema', type=Path, help='Paired serving schema.json with preprocessor hash')
    parser.add_argument('--feature-names', type=Path, help='Paired ordered feature_names.json')
    parser.add_argument('--output', type=Path, help='Report JSON; stdout by default')
    args = parser.parse_args(argv)
    expected = None
    if args.input_json:
        record = json.loads(args.input_json.read_text())
        if not isinstance(record, dict):
            raise ValueError('input-json must contain one raw intake object')
        source = {'kind': 'explicit_input_json'}
    else:
        record, expected, row = validation_input(args.data_dir, args.validation_row)
        source = {'kind': 'validation', 'matrix_row': row}
    report, preprocessor = audit_artifact(args.preprocessor, record, schema_path=args.schema,
                                         feature_names_path=args.feature_names)
    report['input_source'] = source
    passed = True
    if expected is not None:
        actual = _dense(preprocessor.transform(raw_frame(record)))
        passed = actual.shape == expected.shape and np.allclose(actual, expected, rtol=1e-10, atol=1e-10)
        report['validation_matrix_parity'] = {
            'passed': bool(passed), 'actual_shape': list(actual.shape),
            'expected_shape': list(expected.shape),
            'max_abs_difference': float(np.abs(actual - expected).max()) if actual.shape == expected.shape else None,
        }
    payload = json.dumps(report, indent=2, allow_nan=False) + '\n'
    if args.output:
        # Never overwrite the inspected artifact or paired input files.
        protected = [args.preprocessor, args.schema, args.feature_names, args.input_json]
        if any(path is not None and args.output.resolve() == path.resolve() for path in protected):
            raise ValueError('Output must not overwrite an input file')
        if args.data_dir and args.output.resolve().is_relative_to(args.data_dir.resolve()):
            raise ValueError('Output must be outside the read-only prepared bundle')
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload)
    else:
        print(payload, end='')
    return 0 if passed else 2


if __name__ == '__main__':
    raise SystemExit(main())
