"""Read a trusted combined C bundle through the pinned latest Vertex loader.

No training CLI, model, fit, prediction or performance scoring is invoked.
Source packages are imported only after their immutable hashes are checked.
"""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import warnings

sys.dont_write_bytecode = True
REPOSITORY = Path(__file__).resolve().parents[3]
SOURCE_RECORD = Path(__file__).with_name('source-snapshot.json')
CORE = {'intake_features.csv', 'labels_and_splits.csv', 'feature_names.json',
        'train_fitted_preprocessor.joblib', 'audit.json',
        *[f'{prefix}_{split}.{extension}' for split in ('train', 'validation', 'test')
          for prefix, extension in [('X', 'npz'), ('labels', 'csv')]]}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fingerprint(path):
    require(path.is_file() and not path.is_symlink(), f'Expected regular file: {path.name}')
    md5, sha = hashlib.md5(), hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            md5.update(block)
            sha.update(block)
    return {'size': path.stat().st_size, 'md5': md5.hexdigest(), 'sha256': sha.hexdigest()}


def source_packages(snapshot):
    trusted = json.loads(SOURCE_RECORD.read_text())
    require(trusted['commit'] == 'f445d9e3e8ab9356ff45be1c193dc0b57a28bef3', 'Unexpected loader commit')
    recorded = json.loads((snapshot / 'source-hashes.json').read_text())
    require(recorded == trusted, 'Snapshot source record differs from committed evidence')
    for item in trusted['files']:
        relative = Path(item['path'])
        require(not relative.is_absolute() and '..' not in relative.parts, 'Unsafe source record path')
        value = fingerprint(snapshot / relative)
        require(all(value[key] == item[key] for key in ('size', 'sha256')), 'Snapshot source hash differs')
    sys.path.insert(0, str(snapshot))
    loaded = {}
    for item in trusted['files']:
        relative = Path(item['path'])
        module = '.'.join(relative.with_suffix('').parts)
        if module.endswith('.__init__'):
            module = module[:-len('.__init__')]
        imported = importlib.import_module(module)
        require(Path(imported.__file__).resolve() == (snapshot / relative).resolve(),
                f'Imported package is outside the pinned snapshot: {module}')
        loaded[module] = imported
    return loaded, trusted


def bundle_fingerprints(root, require_manifest):
    require(root.is_dir() and not root.is_symlink(), 'Expected a regular bundle directory')
    manifest_path = root / 'manifest.json'
    require(not require_manifest or manifest_path.exists(), 'Published manifest.json is required')
    allowed = CORE | ({'manifest.json'} if manifest_path.exists() else set())
    manifest = None
    if manifest_path.exists():
        fingerprint(manifest_path)
        manifest = json.loads(manifest_path.read_text())
        require(set(manifest['files']) == CORE, 'Manifest must list exactly the 11 C core files')
        require(manifest.get('dataset') == 'austin_los/combined_competing', 'Wrong published dataset')
        require(manifest.get('data_version') == 'v1', 'Wrong published version')
        if manifest.get('split_ids'):
            allowed.add('splits')
        if manifest.get('provenance'):
            allowed.add('provenance')
    require({p.name for p in root.iterdir()} == allowed, 'Unexpected or missing bundle entries')
    result = {name: fingerprint(root / name) for name in sorted(CORE)}
    if manifest is not None:
        result['manifest.json'] = fingerprint(manifest_path)
        for name, value in manifest['files'].items():
            for key in ('size', 'md5'):
                require(result[name][key] == value[key], f'Manifest {key} mismatch: {name}')
            if 'sha256' in value:
                require(result[name]['sha256'] == value['sha256'], f'Manifest SHA mismatch: {name}')
        require(manifest['dvc_nfiles'] == len(CORE), 'Manifest core file count differs')
        require(manifest['dvc_size'] == sum(result[n]['size'] for n in CORE), 'Manifest core bytes differ')
        if 'feature_names_sha256' in manifest:
            require(result['feature_names.json']['sha256'] == manifest['feature_names_sha256'],
                    'Manifest feature-name SHA mismatch')
        if manifest.get('split_ids'):
            expected = {'splits/val_ids_v1.csv', 'splits/test_ids_v1.csv'}
            require(set(manifest['split_ids']) == expected, 'Wrong split-ID inventory')
            split_dir = root / 'splits'
            require(split_dir.is_dir() and not split_dir.is_symlink(), 'Expected regular split-ID directory')
            require({p.name for p in split_dir.iterdir()} == {Path(p).name for p in expected},
                    'Split-ID directory inventory differs')
            for name, value in manifest['split_ids'].items():
                result[name] = fingerprint(root / name)
                require(result[name]['md5'] == value['md5'], 'Published split-ID MD5 differs')
                if 'sha256' in value:
                    require(result[name]['sha256'] == value['sha256'], 'Published split-ID SHA differs')
                if 'size' in value:
                    require(result[name]['size'] == value['size'], 'Published split-ID size differs')
        if manifest.get('provenance'):
            provenance = manifest['provenance']
            require(provenance['prefix'] == 'provenance/', 'Unexpected provenance prefix')
            directory = root / 'provenance'
            require(directory.is_dir() and not directory.is_symlink(), 'Expected regular provenance directory')
            entries = provenance['files']
            require(entries and all(Path(n).name == n and n not in ('.', '..') for n in entries),
                    'Provenance names must be flat safe filenames')
            require({p.name for p in directory.iterdir()} == set(entries), 'Provenance inventory differs')
            for name, value in entries.items():
                result['provenance/' + name] = fingerprint(directory / name)
                require(all(result['provenance/' + name][k] == value[k] for k in ('size', 'md5', 'sha256')),
                        'Provenance size/MD5/SHA differs')
            require(provenance['dvc_nfiles'] == len(entries) and
                    provenance['dvc_size'] == sum(result['provenance/' + n]['size'] for n in entries),
                    'Provenance DVC count/bytes differ')
    return result, manifest


def close_values(np, observed, expected, name):
    require(np.shape(observed) == np.shape(expected) and
            np.allclose(observed, expected, rtol=1e-10, atol=1e-12, equal_nan=False),
            f'Train-only statistic differs: {name}')


def train_statistics(processor, train, np, pd):
    """Recompute statistics with arithmetic only, never estimator.fit."""
    ages = pd.to_numeric(train.raw.age_days_approx, errors='raise').to_numpy(dtype=float)
    require(np.all(np.isnan(ages) | (np.isfinite(ages) & (ages >= 0))), 'Invalid training age')
    require(np.isfinite(ages).any(), 'Cannot verify median without observed training ages')
    median = float(np.nanmedian(ages))
    age_pipeline = processor.named_transformers_['age']
    imputer, scaler = age_pipeline.named_steps['impute'], age_pipeline.named_steps['scale']
    close_values(np, imputer.statistics_, np.asarray([median]), 'age median')
    missing = np.isnan(ages)
    expected_indicators = np.asarray([0] if missing.any() else [], dtype=int)
    require(imputer.add_indicator and np.array_equal(imputer.indicator_.features_, expected_indicators),
            'Age missing-indicator membership differs from training data')
    columns = [np.where(missing, median, ages)]
    if missing.any():
        columns.append(missing.astype(float))
    logged = np.log1p(np.column_stack(columns))
    mean, variance = logged.mean(axis=0), logged.var(axis=0)
    close_values(np, scaler.mean_, mean, 'log-age/indicator mean')
    close_values(np, scaler.var_, variance, 'log-age/indicator variance')
    close_values(np, scaler.scale_, np.where(variance == 0, 1., np.sqrt(variance)), 'age scale')
    require(np.all(np.asarray(scaler.n_samples_seen_) == len(train)), 'Age scaler did not see train row count')
    categorical = [c for c in processor.feature_names_in_ if c not in ('age_days_approx', 'intake_month')]
    pipeline = processor.named_transformers_['cat']
    cat_imputer, encoder = pipeline.named_steps['impute'], pipeline.named_steps['encode']
    require(encoder.min_frequency == 20, 'Unexpected category pooling threshold')
    modes, counts = [], {}
    for i, column in enumerate(categorical):
        values = train.raw[column].dropna()
        require(not values.empty and values.map(lambda v: isinstance(v, str)).all(),
                f'Invalid or entirely missing training category: {column}')
        modes.append(values.mode().iloc[0])
        expected = np.sort(values.unique())
        require(np.array_equal(encoder.categories_[i], expected), f'Encoder categories differ from train: {column}')
        frequencies = train.raw[column].fillna(modes[-1]).value_counts()
        expected_rare = np.sort(frequencies[frequencies < 20].index.to_numpy())
        actual_rare = encoder.infrequent_categories_[i]
        if actual_rare is None:
            actual_rare = np.asarray([], dtype=object)
        require(np.array_equal(actual_rare, expected_rare), f'Rare-category counts differ from train: {column}')
        counts[column] = len(expected)
    require(cat_imputer.statistics_.tolist() == modes, 'Categorical imputation modes differ from train')
    return {'age_median_days': median, 'log_age_means': mean.tolist(),
            'log_age_variances': variance.tolist(), 'scaler_samples_seen': len(train),
            'categorical_levels': counts, 'fit_called': False}


def validate(data_dir, frozen_dir, snapshot, require_manifest=False, chunk_size=8192):
    before, manifest = bundle_fingerprints(data_dir, require_manifest)
    frozen_before = {s: fingerprint(frozen_dir / f'labels_{s}.csv') for s in ('validation', 'test')}
    for split in ('validation', 'test'):
        require(before[f'labels_{split}.csv'] == frozen_before[split], 'Frozen evaluation label bytes changed')
    modules, source = source_packages(snapshot)
    import joblib
    import numpy as np
    import pandas as pd
    from scipy import sparse
    from sklearn.compose import ColumnTransformer
    from sklearn.exceptions import InconsistentVersionWarning
    data = modules['los_cox.data']
    features = modules['los_cox_data.furcast_data'].AAC_FEATURES
    train, validation, test = data.load_splits(data_dir, include_test=True)
    require(test is not None, 'Test contract rows were not loaded')
    names = json.loads((data_dir / 'feature_names.json').read_text())
    require(isinstance(names, list) and len(names) == 90 and all(isinstance(n, str) for n in names) and
            len(set(names)) == 90, 'Expected approved ordered 90-column schema')
    require(fingerprint(data_dir / 'train_fitted_preprocessor.joblib') == before['train_fitted_preprocessor.joblib'],
            'Processor changed before deserialization')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        processor = joblib.load(data_dir / 'train_fitted_preprocessor.joblib')
    require(not any(issubclass(w.category, InconsistentVersionWarning) for w in caught),
            'Processor sklearn version differs from validator environment')
    require(isinstance(processor, ColumnTransformer), 'Artifact must be a preprocessing ColumnTransformer')
    require(processor.feature_names_in_.tolist() == features, 'Processor input is not exactly AAC8')
    require(processor.get_feature_names_out().tolist() == names, 'Processor ordered names differ')
    results = {}
    for split, loaded in [('train', train), ('validation', validation), ('test', test)]:
        raw_labels = pd.read_csv(data_dir / f'labels_{split}.csv', dtype={'episode_id': str, 'animal_id': str})
        require(np.array_equal(raw_labels.matrix_row, np.arange(len(raw_labels))), 'Physical label row order changed')
        for column in ('episode_id', 'animal_id'):
            require(not raw_labels[column].isna().any() and
                    not raw_labels[column].astype(str).str.fullmatch(r'\s*').any(), 'Missing source identifier')
            require(raw_labels[column].astype(str).equals(loaded.labels[column].astype(str)),
                    f'Loader {split}/{column} differs from source labels')
        for column in ('event_type', 'time', 'matrix_row'):
            require(np.array_equal(raw_labels[column].to_numpy(), loaded.labels[column].to_numpy()),
                    f'Loader {split}/{column} differs from source labels')
        require(loaded.labels.event_type.isin([0, 1, 2]).all() and
                np.isfinite(loaded.labels.time).all() and loaded.labels.time.gt(0).all(), 'Invalid event/time domain')
        require(loaded.feature_names == names and loaded.raw.episode_id.equals(loaded.labels.episode_id),
                'Loader feature join/order differs')
        if manifest and split in ('validation', 'test') and manifest.get('split_ids'):
            short = 'val' if split == 'validation' else 'test'
            key = f'splits/{short}_ids_v1.csv'
            identifiers = pd.read_csv(data_dir / key, dtype=str)
            require(list(identifiers) == ['episode_id'] and
                    identifiers.episode_id.tolist() == loaded.labels.episode_id.tolist() and
                    manifest['split_ids'][key]['n'] == len(loaded), 'Published split IDs differ from labels')
        stored = sparse.load_npz(data_dir / f'X_{split}.npz').tocsr()
        require(stored.shape == loaded.X.shape == (len(loaded), 90), 'Matrix dimensions differ')
        maximum = 0.
        for start in range(0, len(loaded), chunk_size):
            end = min(start + chunk_size, len(loaded))
            require(np.array_equal(stored[start:end].toarray().astype(np.float64), loaded.X[start:end]),
                    'Loader matrix values differ from raw NPZ')
            transformed = sparse.csr_matrix(processor.transform(loaded.raw.iloc[start:end][features]))
            require(transformed.shape == (end - start, 90) and np.isfinite(transformed.data).all(),
                    'Invalid companion transform')
            difference = transformed - sparse.csr_matrix(loaded.X[start:end])
            error = float(np.abs(difference.data).max()) if difference.nnz else 0.
            require(np.isfinite(error) and error <= 1e-12, 'Companion transform differs from stored matrix')
            maximum = max(maximum, error)
        results[split] = {'rows': len(loaded), 'shape': list(loaded.X.shape), 'dtype': str(loaded.X.dtype),
                          'all_loader_values_and_label_fields_equal_source': True,
                          'full_transform_rows': len(loaded), 'maximum_absolute_transform_error': maximum}
    stats = train_statistics(processor, train, np, pd)
    require(before == bundle_fingerprints(data_dir, require_manifest)[0], 'Input bundle changed during validation')
    require(frozen_before == {s: fingerprint(frozen_dir / f'labels_{s}.csv') for s in frozen_before},
            'Frozen evaluation sources changed')
    for item in source['files']:
        require(fingerprint(snapshot / item['path'])['sha256'] == item['sha256'], 'Source snapshot changed')
    require(not any(m == 'los_cox.models' or m.startswith('los_cox.models.') for m in sys.modules),
            'Unexpected model module import')
    return {'status': 'passed', 'loader': 'los_cox.data.load_splits(include_test=True)',
            'source_commit': source['commit'], 'source_record_sha256': fingerprint(SOURCE_RECORD)['sha256'],
            'upstream_training_CLI': source['upstream_training_CLI'], 'bundle_files': before,
            'manifest_validation': 'passed' if manifest is not None else 'not_present_prepublication',
            'frozen_validation_test_labels_byte_identical': True, 'splits': results,
            'processor_train_only_statistics': stats, 'all_source_and_data_hashes_unchanged': True,
            'model_imported_or_fitted': False, 'processor_fit_called': False,
            'test_rows_read_for_integrity': True, 'prediction_or_performance_scoring': False}


def remote_default_consumer(uri, snapshot, gcs_site_packages=None):
    """Exercise the unmodified GCS materializer with its default test exclusion.

    The complete local C readback is validated separately by ``validate``.
    Appending an existing DVC environment exposes gcsfs without installing it or
    replacing packages already present in the read-only interpreter.
    """
    require(uri.startswith('gs://'), '--data-uri must be a real GCS URI')
    modules, source = source_packages(snapshot)
    if gcs_site_packages is not None:
        require(gcs_site_packages.is_dir(), 'GCS site-packages directory is missing')
        sys.path.append(str(gcs_site_packages))
    import numpy as np
    import gcsfs
    data = modules['los_cox.data']
    downloaded = data.materialize_data(uri, include_test=False)
    inventory = {p.name for p in downloaded.iterdir()}
    require(not (inventory & set(data.TEST_FILES)), 'Default materializer fetched a test/master file')
    manifest = json.loads((downloaded / 'manifest.json').read_text())
    require(manifest['dataset'] == 'austin_los/combined_competing' and
            manifest['data_version'] == 'v1', 'Wrong materialized data version')
    require(manifest.get('dry_run') is not True and not manifest.get('pending'),
            'A dry-run/pending manifest is not a formal publication')
    used = {name: fingerprint(downloaded / name) for name in data.SPLIT_FILES}
    for name, value in used.items():
        expected = manifest['files'][name]
        require(value['md5'] == expected['md5'] and value['size'] == expected['size'],
                f'Materialized file differs from publication: {name}')
        if 'sha256' in expected:
            require(value['sha256'] == expected['sha256'], f'Materialized SHA differs: {name}')
    train, validation, test = data.load_splits(downloaded, include_test=False)
    require(test is None and train.X.shape[1] == validation.X.shape[1] == 90,
            'Default remote loader did not return the approved schema')
    require(np.isfinite(train.X).all() and np.isfinite(validation.X).all(), 'Nonfinite remote matrices')
    require(used == {name: fingerprint(downloaded / name) for name in used},
            'Materialized data changed while loading')
    filesystem = modules['los_cox.io_utils']._fs()
    session = getattr(filesystem, '_session', None)
    return {'status': 'passed', 'URI': uri, 'source_commit': source['commit'],
            'actual_materializer': 'los_cox.data.materialize_data(include_test=False)',
            'actual_loader': 'los_cox.data.load_splits(include_test=False)',
            'materialized_directory': str(downloaded), 'downloaded_top_level_files': sorted(inventory),
            'used_file_fingerprints': used, 'manifest_sha256': fingerprint(downloaded / 'manifest.json')['sha256'],
            'train_shape': list(train.X.shape), 'validation_shape': list(validation.X.shape),
            'test_or_master_data_downloaded': False, 'test_loaded': False,
            'gcsfs_version': gcsfs.__version__, 'gcsfs_module': str(Path(gcsfs.__file__).resolve()),
            'aiohttp_session_trust_env': getattr(session, 'trust_env', None),
            'scoped_proxy_present': bool(os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')),
            'environment_install_or_training_code_change': False, 'fit_or_scoring': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--frozen-dir', type=Path, required=True)
    parser.add_argument('--source-snapshot', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--require-manifest', action='store_true')
    parser.add_argument('--chunk-size', type=int, default=8192)
    parser.add_argument('--data-uri', help='Also exercise the latest default no-test GCS materializer/loader')
    parser.add_argument('--gcs-site-packages', type=Path,
                        help='Append an existing gcsfs environment; never install packages')
    args = parser.parse_args()
    require(args.chunk_size > 0, 'Chunk size must be positive')
    roots = [p.resolve() for p in (args.data_dir, args.frozen_dir, args.source_snapshot, REPOSITORY)]
    output = args.report.resolve()
    require(not args.report.is_symlink() and not output.exists() and
            not any(output.is_relative_to(root) for root in roots), 'Report must be a new external file')
    remote = (remote_default_consumer(args.data_uri, args.source_snapshot.resolve(), args.gcs_site_packages)
              if args.data_uri else None)
    result = validate(args.data_dir.resolve(), args.frozen_dir.resolve(), args.source_snapshot.resolve(),
                      args.require_manifest, args.chunk_size)
    if remote is not None:
        require(remote['manifest_sha256'] == result['bundle_files'].get('manifest.json', {}).get('sha256'),
                'Default GCS consumer and complete local readback use different manifests')
        result['remote_default_consumer'] = remote
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')
    print(json.dumps({'status': result['status'], 'splits': result['splits'],
                      'processor_fit_called': False, 'prediction_or_performance_scoring': False}, indent=2))


if __name__ == '__main__':
    main()
