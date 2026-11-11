"""cox_cs must never silently degrade: short Coxnet paths are refit, and all-zero cause models are flagged."""
import numpy as np
import pandas as pd
import pytest

from los_cox.data import Split
from los_cox.models import cox_cs as cox_mod
from los_cox.models.cox_cr import CauseSpecificCox
from los_cox.models.cox_cs import CoxCS, DegenerateCauseWarning, MIN_PATH_LENGTH


def _split(rng, n, start):
    X = rng.normal(size=(n, 6))
    t_adopt = rng.exponential(1 / (0.03 * np.exp(0.7 * X[:, 0])))
    t_other = rng.exponential(1 / (0.02 * np.exp(0.7 * X[:, 1])))
    t_cens = rng.uniform(20, 150, n)
    time = np.maximum(np.minimum.reduce([t_adopt, t_other, t_cens]), 0.5)
    event = np.where(time == t_cens, 0, np.where(t_adopt <= t_other, 1, 2))
    labels = pd.DataFrame({'episode_id': [f'e{start + i}' for i in range(n)], 'animal_id': np.arange(start, start + n),
                           'time': time, 'event_type': event})
    raw = pd.DataFrame({'age_days_approx': rng.uniform(30, 3000, n)})
    return Split(X, labels, raw, feature_names=[f'f{i}' for i in range(6)])


@pytest.fixture(scope='module')
def data():
    rng = np.random.default_rng(1)
    return _split(rng, 400, 0), _split(rng, 300, 10_000)


def _truncate_other_path(monkeypatch, length=6):
    original = CauseSpecificCox.fit

    def fit(self, X, labels, raw=None):
        original(self, X, labels, raw)
        m = self.m_other
        m.alphas_, m.coef_, m.offset_ = m.alphas_[:length], m.coef_[:, :length], m.offset_[:length]
        m.deviance_ratio_, m._baseline_models = m.deviance_ratio_[:length], m._baseline_models[:length]
        return self
    monkeypatch.setattr(CauseSpecificCox, 'fit', fit)


def test_normal_path_is_untouched(data):
    train, val = data
    model = CoxCS().fit(train, val)
    assert model.path_fix_ == {} and model.degenerate_causes_ == []
    assert len(model.model.m_other.alphas_) >= MIN_PATH_LENGTH


def test_short_path_is_refit_in_chunks(data, monkeypatch):
    train, val = data
    _truncate_other_path(monkeypatch)
    with pytest.warns(UserWarning, match='stopped after 6 alphas'):
        model = CoxCS().fit(train, val)
    m = model.model.m_other
    assert model.path_fix_ == {'other': 'chunked'}
    assert len(m.alphas_) == m.coef_.shape[1] == len(m._baseline_models) == 100
    assert np.all(np.diff(m.alphas_) < 0)
    assert np.count_nonzero(model.selected_coef('other')) > 0
    cif_adopt, cif_other, surv = model.predict_curves(val)
    assert np.isfinite(surv).all() and cif_other[:, -1].max() > 0


def test_still_short_after_refit_raises(data, monkeypatch):
    train, val = data
    _truncate_other_path(monkeypatch)
    monkeypatch.setattr(cox_mod, 'fit_chunked_path', lambda reference, *a, **k: reference)
    with pytest.warns(UserWarning), pytest.raises(RuntimeError, match='only 6 alphas'):
        CoxCS().fit(train, val)


def test_all_zero_selected_coefficients_warn(data, monkeypatch):
    train, val = data
    original = CauseSpecificCox.select_alpha

    def select_strongest(self, X_val, labels_val, labels_train):
        path = original(self, X_val, labels_val, labels_train)
        self.alpha_other = float(self.m_other.alphas_[0])        # alpha_max: every coefficient is zero
        return path
    monkeypatch.setattr(CauseSpecificCox, 'select_alpha', select_strongest)
    with pytest.warns(DegenerateCauseWarning, match='other'):
        model = CoxCS().fit(train, val)
    assert model.degenerate_causes_ == ['other']
    assert model.tracking_info()['config']['degenerate_causes'] == ['other']


def test_all_zero_selected_coefficients_fail_when_configured(data, monkeypatch):
    train, val = data
    original = CauseSpecificCox.select_alpha

    def select_strongest(self, X_val, labels_val, labels_train):
        path = original(self, X_val, labels_val, labels_train)
        self.alpha_other = float(self.m_other.alphas_[0])
        return path
    monkeypatch.setattr(CauseSpecificCox, 'select_alpha', select_strongest)
    with pytest.raises(RuntimeError, match='fail_on_degenerate_cause'):
        CoxCS(fail_on_degenerate_cause=True).fit(train, val)
