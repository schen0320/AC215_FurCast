"""legacy_min_year: drops only legacy TRAIN rows before the year; null changes nothing; validation is untouched."""
import json

import numpy as np
import pandas as pd
import pytest
import yaml
from scipy import sparse

from los_cox.data import Split, filter_legacy
from los_cox.scripts import train as train_script


def _labels(ids, years):
    n = len(ids)
    return pd.DataFrame({'episode_id': ids, 'animal_id': np.arange(n),
                         'prediction_time': [f'{y}-06-01 10:00:00-05:00' for y in years],
                         'time': np.linspace(1, 60, n), 'event_type': np.tile([1, 2, 0], n)[:n]})


def test_filter_legacy_unit():
    ids = ['austin_legacy:A1', 'austin_legacy:A2', 'austin_legacy:A3', 'austin_current:1', 'austin_current:2']
    split = Split(np.arange(10.0).reshape(5, 2), _labels(ids, [2015, 2021, 2023, 2025, 2025]),
                  pd.DataFrame({'age_days_approx': np.ones(5)}), ['a', 'b'])
    same, stats = filter_legacy(split, None)
    assert same is split
    assert stats == {'legacy_min_year': None, 'train_rows_current': 2, 'train_rows_legacy_total': 3,
                     'train_rows_legacy_kept': 3}
    kept, stats = filter_legacy(split, 2021)
    assert kept.labels.episode_id.tolist() == ids[1:]          # only the 2015 legacy row is dropped
    assert np.array_equal(kept.X, split.X[1:])
    assert stats['train_rows_legacy_kept'] == 2 and stats['train_rows_current'] == 2
    kept, _ = filter_legacy(split, 2030)
    assert kept.labels.episode_id.tolist() == ids[3:]          # current rows are never dropped


def write_preprocessor(data, features):
    """Minimal fitted preprocessor whose output columns equal `features` (stands in for the real one)."""
    import joblib
    from sklearn.compose import ColumnTransformer
    ct = ColumnTransformer([('keep', 'passthrough', list(features))], verbose_feature_names_out=False)
    ct.fit(pd.DataFrame(np.zeros((2, len(features))), columns=list(features)))
    joblib.dump(ct, data / 'train_fitted_preprocessor.joblib')


@pytest.fixture
def data_with_legacy(tmp_path):
    rng = np.random.default_rng(3)
    data = tmp_path / 'data'
    data.mkdir()
    features = ['age__age_days_approx', 'cat__species_Cat', 'cat__species_Dog']
    raws = []
    for split, n, start in (('train', 120, 0), ('validation', 60, 10_000)):
        legacy = np.arange(n) < (60 if split == 'train' else 0)
        years = np.where(legacy, np.where(np.arange(n) < 30, 2016, 2023), 2025)
        ids = [f'austin_legacy:A{start + i}' if legacy[i] else f'austin_current:{start + i}' for i in range(n)]
        X = rng.normal(size=(n, 3))
        time = np.maximum(rng.exponential(25, n), 0.5)
        event = rng.choice([0, 1, 2], n, p=[.15, .45, .4])
        labels = pd.DataFrame({'episode_id': ids, 'animal_id': np.arange(start, start + n),
                               'prediction_time': [f'{y}-06-01 10:00:00-05:00' for y in years],
                               'censor_cutoff': '2026-01-01T00:00:00-06:00', 'event_type': event, 'time': time,
                               'event_cause_snapshot': 'x', 'duration_days_snapshot': time, 'matrix_row': np.arange(n)})
        sparse.save_npz(data / f'X_{split}.npz', sparse.csr_matrix(X))
        labels.to_csv(data / f'labels_{split}.csv', index=False)
        raws.append(pd.DataFrame({'episode_id': ids, 'species': 'Dog', 'intake_type': 'Stray', 'intake_condition': 'Normal',
                                  'sex_at_intake': 'Male', 'breed_at_intake': 'Mixed', 'color_at_intake': 'Black',
                                  'age_days_approx': rng.uniform(30, 3000, n), 'intake_month': 6}))
    pd.concat(raws).to_csv(data / 'intake_features.csv', index=False)
    (data / 'feature_names.json').write_text(json.dumps(features))
    write_preprocessor(data, features)
    return data


def _run(data, tmp_path, name, *extra):
    out = tmp_path / name
    config = train_script.Path(train_script.__file__).parents[1] / 'configs' / 'km_baseline.yaml'
    train_script.run(['--model', 'km_baseline', '--config', str(config), '--data-uri', str(data),
                      '--output-uri', str(out), '--no-wandb', *extra])
    run_dir = out / 'km_baseline' / 'local'
    return json.loads((run_dir / 'metrics.json').read_text())['val'], yaml.safe_load((run_dir / 'config.yaml').read_text())


def test_null_is_identical_and_filter_keeps_validation(data_with_legacy, tmp_path):
    default, cfg_default = _run(data_with_legacy, tmp_path, 'default')
    explicit_null, _ = _run(data_with_legacy, tmp_path, 'null', '--legacy-min-year', 'null')
    filtered, cfg = _run(data_with_legacy, tmp_path, 'filtered', '--legacy-min-year', '2020')
    assert default == explicit_null
    assert cfg_default['legacy_min_year'] is None and cfg_default['train_rows_legacy_kept'] == 60
    assert cfg['legacy_min_year'] == 2020
    assert (cfg['train_rows_current'], cfg['train_rows_legacy_total'], cfg['train_rows_legacy_kept']) == (60, 60, 30)
    assert filtered['n'] == default['n'] == 60 and filtered['d0/n'] == default['d0/n']
    assert filtered != default                                  # the train population really changed
