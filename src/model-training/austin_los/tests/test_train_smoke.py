"""Smoke test for los-cox-train on synthetic data with the real file layout and column names.

Runs fully offline (--no-wandb, local data and output), with sockets disabled and test files planted in the data
directory to prove they are never opened without --eval-test.
"""
import json
import socket
import sys

import numpy as np
import pandas as pd
import pytest
import yaml
from scipy import sparse

from los_cox.scripts import train as train_script

FEATURES = ['age__age_days_approx', 'age__missingindicator_age_days_approx', 'month__intake_month_sin',
            'month__intake_month_cos', 'cat__species_Cat', 'cat__species_Dog',
            'cat__intake_type_Stray', 'cat__intake_type_Owner Surrender']
LABEL_COLUMNS = ['episode_id', 'animal_id', 'prediction_time', 'censor_cutoff', 'event_type', 'time',
                 'event_cause_snapshot', 'duration_days_snapshot', 'matrix_row']
RAW_COLUMNS = ['episode_id', 'species', 'intake_type', 'intake_condition', 'sex_at_intake', 'breed_at_intake',
               'color_at_intake', 'age_days_approx', 'intake_month']


def _split(rng, name, n, start_id):
    X = rng.normal(size=(n, len(FEATURES)))
    X[:, 4] = rng.random(n) < 0.5
    X[:, 5] = 1 - X[:, 4]
    hazard_adopt = 0.03 * np.exp(0.6 * X[:, 0])
    t_adopt, t_other = rng.exponential(1 / hazard_adopt), rng.exponential(1 / 0.02, n)
    t_cens = rng.uniform(20, 150, n)
    time = np.maximum(np.minimum.reduce([t_adopt, t_other, t_cens]), 0.5)
    event = np.where(time == t_cens, 0, np.where(t_adopt <= t_other, 1, 2))
    ids = [f'austin_current:{start_id + i}:2025-06-16T11:16:00-05:00' for i in range(n)]
    labels = pd.DataFrame({
        'episode_id': ids, 'animal_id': np.arange(start_id, start_id + n), 'prediction_time': '2025-06-16 11:16:00-05:00',
        'censor_cutoff': '2026-01-01T00:00:00-06:00', 'event_type': event, 'time': time,
        'event_cause_snapshot': np.select([event == 1, event == 2], ['adoption', 'other_exit'], 'censored'),
        'duration_days_snapshot': time, 'matrix_row': np.arange(n)})[LABEL_COLUMNS]
    raw = pd.DataFrame({
        'episode_id': ids, 'species': np.where(X[:, 4] == 1, 'Cat', 'Dog'),
        'intake_type': rng.choice(['Stray', 'Owner Surrender'], n), 'intake_condition': 'Normal',
        'sex_at_intake': rng.choice(['Male', 'Female', 'Unknown'], n, p=[.45, .45, .1]),
        'breed_at_intake': 'Mixed', 'color_at_intake': 'Black', 'age_days_approx': rng.uniform(30, 3000, n),
        'intake_month': rng.integers(1, 13, n)})[RAW_COLUMNS]
    return sparse.csr_matrix(X), labels, raw


def write_preprocessor(data, features):
    """Minimal fitted preprocessor whose output columns equal `features` (stands in for the real one)."""
    import joblib
    from sklearn.compose import ColumnTransformer
    ct = ColumnTransformer([('keep', 'passthrough', list(features))], verbose_feature_names_out=False)
    ct.fit(pd.DataFrame(np.zeros((2, len(features))), columns=list(features)))
    joblib.dump(ct, data / 'train_fitted_preprocessor.joblib')


@pytest.fixture
def synthetic_data_dir(tmp_path):
    rng = np.random.default_rng(0)
    data = tmp_path / 'data'
    data.mkdir()
    raws = []
    for i, (name, n) in enumerate((('train', 80), ('validation', 60), ('test', 40))):
        X, labels, raw = _split(rng, name, n, start_id=10000 * (i + 1))
        sparse.save_npz(data / f'X_{name}.npz', X)
        labels.to_csv(data / f'labels_{name}.csv', index=False)
        raws.append(raw)
    pd.concat(raws).to_csv(data / 'intake_features.csv', index=False)
    (data / 'labels_and_splits.csv').write_text('episode_id,split\n')
    (data / 'feature_names.json').write_text(json.dumps(FEATURES))
    write_preprocessor(data, FEATURES)
    return data


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError(f'network call attempted: {args}')
    monkeypatch.setattr(socket.socket, 'connect', refuse)
    monkeypatch.setattr(socket, 'create_connection', refuse)


_opened = []
sys.addaudithook(lambda event, args: _opened.append(str(args[0]))
                 if event == 'open' and args and isinstance(args[0], (str, bytes)) else None)


@pytest.mark.parametrize('model', ['cox_cs', 'km_baseline', 'lgbm'])
def test_train_offline(model, synthetic_data_dir, tmp_path, no_network, monkeypatch):
    monkeypatch.setenv('WANDB_MODE', 'disabled')
    out = tmp_path / 'out'
    config = train_script.Path(train_script.__file__).parents[1] / 'configs' / f'{model}.yaml'
    if model == 'cox_cs':
        # Synthetic 'other' exits carry no signal, so that cause legitimately selects all-zero coefficients:
        # keep it a warning here (production config fails on it).
        cfg = yaml.safe_load(config.read_text())
        cfg['params']['fail_on_degenerate_cause'] = False
        config = tmp_path / 'cox_cs.yaml'
        config.write_text(yaml.safe_dump(cfg))
    _opened.clear()
    saved = train_script.run(['--model', model, '--config', str(config), '--data-uri', str(synthetic_data_dir),
                              '--output-uri', str(out), '--no-wandb'])
    run_dir = out / model / 'local'
    assert saved == str(run_dir.resolve())
    for name in ('model.joblib', 'metrics.json', 'schema.json', 'config.yaml'):
        assert (run_dir / name).exists(), name
    test_opens = [p for p in _opened if p.startswith(str(synthetic_data_dir))
                  and p.rsplit('/', 1)[-1] in ('X_test.npz', 'labels_test.csv', 'labels_and_splits.csv')]
    assert test_opens == []
    assert any(p.endswith('X_train.npz') for p in _opened), 'audit hook saw no data opens'
    import hashlib
    schema = json.loads((run_dir / 'schema.json').read_text())
    assert (run_dir / 'preprocessor.joblib').exists()
    assert schema['preprocessor']['sha256'] == hashlib.sha256((run_dir / 'preprocessor.joblib').read_bytes()).hexdigest()
    assert schema['preprocessor']['sha256'] == hashlib.sha256(
        (synthetic_data_dir / 'train_fitted_preprocessor.joblib').read_bytes()).hexdigest()
    assert schema['feature_names'] == FEATURES
    assert schema['feature_names_sha256'] == hashlib.sha256((synthetic_data_dir / 'feature_names.json').read_bytes()).hexdigest()
    metrics = json.loads((run_dir / 'metrics.json').read_text())
    assert set(metrics) == {'val'}
    assert all(isinstance(v, float) for v in metrics['val'].values())
    # target-2 (adoption) landmark keys must match across models; LOS (rmst) keys exist only for curve models
    landmark_keys = {k for k in metrics['val'] if k.startswith(('d0/', 'd30/')) and 'rmst' not in k}
    _landmark_keys[model] = landmark_keys
    assert {'d0/brier_adopt_30d', 'd0/bss_adopt_30d', 'd0/citl_adopt_30d', 'd30/c_index_adopt_30d'} <= landmark_keys
    curve_keys = {'brier_30', 'bss_90', 'c_index', 'citl_90', 'ibs_adopt_0_90', 'auc_at_30d', 'rmst_mae_180'}
    if model == 'lgbm':
        assert not curve_keys & set(metrics['val'])     # not applicable -> not logged (never 0 or fake)
        schema = json.loads((run_dir / 'schema.json').read_text())
        assert 'landmark_day' in [f['name'] for f in schema['features']]
    else:
        assert curve_keys <= set(metrics['val'])


_landmark_keys = {}


def test_landmark_keys_identical_across_models():
    if len(_landmark_keys) < 3:
        pytest.skip('runs after test_train_offline for all models')
    assert _landmark_keys['cox_cs'] == _landmark_keys['km_baseline'] == _landmark_keys['lgbm']


def test_eval_test_flag_scores_test(synthetic_data_dir, tmp_path, no_network):
    config = train_script.Path(train_script.__file__).parents[1] / 'configs' / 'km_baseline.yaml'
    train_script.run(['--model', 'km_baseline', '--config', str(config), '--data-uri', str(synthetic_data_dir),
                      '--output-uri', str(tmp_path / 'out'), '--no-wandb', '--eval-test'])
    metrics = json.loads((tmp_path / 'out' / 'km_baseline' / 'local' / 'metrics.json').read_text())
    assert set(metrics) == {'val', 'test'}


def test_preprocessor_column_mismatch_fails(synthetic_data_dir, tmp_path, no_network):
    write_preprocessor(synthetic_data_dir, FEATURES[::-1])          # same columns, wrong order
    config = train_script.Path(train_script.__file__).parents[1] / 'configs' / 'km_baseline.yaml'
    with pytest.raises(ValueError, match='preprocessor output columns'):
        train_script.run(['--model', 'km_baseline', '--config', str(config), '--data-uri', str(synthetic_data_dir),
                          '--output-uri', str(tmp_path / 'out'), '--no-wandb'])


def test_v2_zip_input_and_flat_output_overwrite(synthetic_data_dir, tmp_path, no_network):
    import zipfile
    archive = tmp_path / 'clean.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        for p in synthetic_data_dir.iterdir():
            if p.is_file():
                z.write(p, p.name)
    out = tmp_path / 'model'
    config = train_script.Path(train_script.__file__).parents[1] / 'configs' / 'km_baseline.yaml'
    args = ['--model', 'km_baseline', '--config', str(config), '--data-uri', str(archive),
            '--output-uri', str(out), '--flat-output', '--no-wandb']
    saved = train_script.run(args)
    assert saved == str(out.resolve())
    (out / 'metrics.json').write_text('stale')
    train_script.run(args)
    assert set(json.loads((out / 'metrics.json').read_text())) == {'val'}
    assert (out / 'preprocessor.joblib').exists()
    assert not (out / 'km_baseline').exists()


def test_uploaded_package_runner_executes_source(synthetic_data_dir, tmp_path):
    import importlib.util
    import subprocess
    import zipfile
    here = train_script.Path(train_script.__file__).parents[1]
    spec = importlib.util.spec_from_file_location('source_package_test', here / 'package.py')
    package = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    archive = package.build_package(tmp_path / 'austin-los-trainer.tar.gz')
    clean = tmp_path / 'clean.zip'
    with zipfile.ZipFile(clean, 'w') as z:
        for path in synthetic_data_dir.iterdir():
            if path.is_file():
                z.write(path, path.name)
    output = tmp_path / 'package-model'
    subprocess.run([sys.executable, str(here/'package_runner.py'), '--package-uri', str(archive),
                    '--model','km_baseline','--config','configs/km_baseline.yaml',
                    '--data-uri',str(clean),'--output-uri',str(output),'--flat-output','--no-wandb'], check=True)
    assert (output/'model.joblib').exists()
    assert (output/'preprocessor.joblib').exists()
    assert set(json.loads((output/'metrics.json').read_text())) == {'val'}
