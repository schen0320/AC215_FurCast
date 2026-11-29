"""Censoring weights, split isolation, and real LightGBM candidate compatibility on synthetic data."""
from copy import deepcopy

import joblib
import numpy as np
import pandas as pd
import pytest

from los_cox.data import Split
from los_cox.landmark import landmark_ipcw_weights, stack_landmarks, stack_landmarks_ipcw
from los_cox.models.lgbm import LGBMLandmark


def _split(time, event, seed=0):
    time = np.asarray(time, dtype=float)
    n = len(time)
    rng = np.random.default_rng(seed)
    labels = pd.DataFrame({'time': time, 'event_type': event,
                           'episode_id': [f'{seed}:{i}' for i in range(n)],
                           'animal_id': [f'{seed}:{i}' for i in range(n)]})
    raw = pd.DataFrame({'age_days_approx': rng.uniform(30, 3000, n)})
    return Split(rng.normal(size=(n, 2)), labels, raw, ['x', 'noise'])


def _simulated(seed, n=160):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    adopt = rng.exponential(20 * np.exp(-0.6 * x))
    other = rng.exponential(35, n)
    censor = rng.uniform(2, 80, n)
    time = np.maximum(np.minimum.reduce([adopt, other, censor]), .01)
    event = np.where(censor <= np.minimum(adopt, other), 0, np.where(adopt <= other, 1, 2))
    split = _split(time, event, seed)
    split.X[:, 0] = x
    return split


def _model(weighting='none'):
    return LGBMLandmark(censoring_weighting=weighting, landmarks=(0, 10), horizon_days=30,
                        early_stopping_rounds=5, seed=42,
                        lgbm={'n_estimators': 20, 'min_child_samples': 5, 'num_leaves': 7,
                              'verbosity': -1, 'n_jobs': 1})


def test_no_censoring_is_unit_weight_and_preserves_stacked_rows():
    split = _split([1, 2, 12, 20, 30, 40], [1, 2, 1, 2, 1, 2])
    expected = stack_landmarks(split, (0, 10), 20)
    X, y, days, weights, stats = stack_landmarks_ipcw(split, (0, 10), 20)
    for got, old in zip((X, y, days), expected[:3]):
        np.testing.assert_array_equal(got, old)
    np.testing.assert_array_equal(weights, 1.)
    assert all(s['effective_sample_size'] == s['n'] for s in stats.values())
    assert not any(s['ipcw_floor_triggered'] for s in stats.values())


def test_shifted_landmark_boundaries_and_tied_exit_before_censor():
    # At d+2 the exit uses G(2-)=1, then the tied censor reduces G to 4/5.
    # At d+h the adoption is observed and the censor is excluded; G(h)=2/5 for the last row.
    w, stats = landmark_ipcw_weights([10, 12, 12, 15, 20, 20, 21], [1, 1, 0, 2, 1, 0, 0], 10, 10)
    np.testing.assert_allclose(w, [0, 1, 0, 1.25, 1.25, 0, 2.5])
    assert stats['weight_sum'] == 6
    assert stats['n_positive_weight'] == 4
    assert stats['weight_max'] == 2.5
    assert stats['effective_sample_size'] == pytest.approx(36 / np.square(w).sum())


def test_weights_match_hand_computed_censoring_adjusted_binary_loss():
    # One early adoption, one censor, a competing exit, and one adoption after h.
    split = _split([1, 2, 3, 4], [1, 0, 2, 1])
    _, y, _, w, _ = stack_landmarks_ipcw(split, (0,), 3)
    np.testing.assert_allclose(y, [1, 0, 0])
    np.testing.assert_allclose(w, [1, 1.5, 1.5])
    assert np.average(y, weights=w) == .25  # complete-case fraction would be 1/3


def test_floor_is_reported_and_weights_stay_finite():
    w, stats = landmark_ipcw_weights([1] * 21 + [2], [0] * 21 + [1], 0, 3)
    assert stats['ipcw_floor_triggered']
    assert stats['weight_max'] == 20
    assert stats['effective_sample_size'] == 1
    assert np.isfinite(w).all()


def test_empty_risk_set_and_all_window_censored_have_zero_weight():
    for d, time, event in [(10, [2, 5], [1, 2]), (0, [2, 5], [0, 0]), (0, [], [])]:
        w, stats = landmark_ipcw_weights(time, event, d, 10)
        assert not w.any()
        assert stats['weight_sum'] == stats['effective_sample_size'] == 0
        assert stats['n_positive_weight'] == 0
    X, y, days, w, _ = stack_landmarks_ipcw(_split([2, 5], [0, 0]), (0,), 10)
    assert X.shape == (0, 4) and len(y) == len(days) == len(w) == 0


@pytest.mark.parametrize('time,event,d,h', [([0], [1], 0, 30), ([np.nan], [1], 0, 30),
                                          ([1], [1.5], 0, 30), ([1], [1], -1, 30),
                                          ([1], [1], 0, 0), ([1, 2], [1], 0, 30)])
def test_invalid_ipcw_inputs_fail_clearly(time, event, d, h):
    with pytest.raises(ValueError):
        landmark_ipcw_weights(time, event, d, h)


def test_model_rejects_empty_or_single_class_training_and_empty_validation():
    valid = _simulated(1)
    for bad in (_split([2, 5], [0, 0]), _split([2, 5], [1, 1])):
        with pytest.raises(ValueError, match='both adoption classes'):
            _model('ipcw').fit(bad, valid)
    with pytest.raises(ValueError, match='labeled validation rows'):
        _model('ipcw').fit(valid, _split([2, 5], [0, 0]))
    with pytest.raises(ValueError, match='censoring_weighting'):
        _model('class_balanced')


def test_actual_fit_uses_separate_train_and_validation_weights_and_reloads(tmp_path, monkeypatch):
    import lightgbm as lgb

    original_fit = lgb.LGBMClassifier.fit
    received = []

    def recording_fit(self, X, y, **kwargs):
        received.append((kwargs['sample_weight'].copy(), kwargs['eval_sample_weight'][0].copy()))
        return original_fit(self, X, y, **kwargs)

    monkeypatch.setattr(lgb.LGBMClassifier, 'fit', recording_fit)
    train, val = _simulated(2), _simulated(3)
    candidate = _model('ipcw').fit(train, val)
    expected_train = stack_landmarks_ipcw(train, (0, 10), 30)[3]
    expected_val = stack_landmarks_ipcw(val, (0, 10), 30)[3]
    np.testing.assert_array_equal(received[0][0], expected_train)
    np.testing.assert_array_equal(received[0][1], expected_val)
    changed_val = deepcopy(val)
    changed_val.labels.loc[changed_val.labels.event_type.eq(0), 'event_type'] = 2
    _model('ipcw').fit(train, changed_val)
    np.testing.assert_array_equal(received[0][0], received[1][0])
    assert not np.array_equal(received[0][1], received[1][1])
    pred = candidate.predict_adopt_prob(val, 10, 30)
    assert pred.shape == (len(val),) and np.isfinite(pred).all() and ((0 <= pred) & (pred <= 1)).all()
    path = tmp_path / 'candidate.joblib'
    joblib.dump(candidate, path)
    restored = joblib.load(path)
    np.testing.assert_array_equal(restored.predict_adopt_prob(val, 10, 30), pred)
    assert restored.censoring_weighting == 'ipcw'
    assert restored.feature_names_ == ['x', 'noise', 'landmark_day', 'age_at_landmark_days']
    assert 'effective_sample_size' in restored.train_stats_['d0']


def test_no_censoring_real_fit_matches_unweighted_model():
    train, val = _simulated(4), _simulated(5)
    # This experiment has fully observed outcomes, so IPCW should make no numerical change.
    train.labels.loc[train.labels.event_type.eq(0), 'event_type'] = 2
    val.labels.loc[val.labels.event_type.eq(0), 'event_type'] = 2
    unweighted, weighted = _model().fit(train, val), _model('ipcw').fit(train, val)
    np.testing.assert_allclose(weighted.predict_adopt_prob(val, 0, 30),
                               unweighted.predict_adopt_prob(val, 0, 30), rtol=0, atol=1e-12)
    assert unweighted.censoring_weighting == 'none'
