import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.product_outputs import assign_tier, conditional_curves, elapsed_days, product_outputs
from scripts.evaluate_product_outputs import landmark_status, landmark_targets, score_landmark
from scripts.check_window_support import calculate_support


def make_curves(n=3, rate=0.02):
    t = np.arange(91, dtype=float)
    survival = np.tile(np.exp(-rate * t), (n, 1))
    adopt = 0.6 * (1 - survival)
    other = 0.4 * (1 - survival)
    return adopt, other


def test_elapsed_days_floors_each_episode_and_rejects_negative_duration():
    assert elapsed_days(['2026-01-01T12:00:00Z', '2026-01-02T00:00:00Z'],
                        ['2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z']).tolist() == [0, 1]
    with pytest.raises(ValueError, match='precede'):
        elapsed_days('2026-01-01T00:00:00Z', '2026-01-02T00:00:00Z')


def test_day_zero_conditional_curves_match_original_curves():
    adopt, other = make_curves()
    got_adopt, got_other, got_survival = conditional_curves(adopt, other, 0, h=90)
    np.testing.assert_allclose(got_adopt, adopt)
    np.testing.assert_allclose(got_other, other)
    np.testing.assert_allclose(got_survival, 1 - adopt - other)


def test_conditional_curves_sum_to_one_and_are_monotone():
    adopt, other = make_curves()
    got_adopt, got_other, got_survival = conditional_curves(adopt, other, [7, 14, 30], h=30)
    np.testing.assert_allclose(got_adopt + got_other + got_survival, 1, atol=1e-9)
    assert (np.diff(got_adopt, axis=1) >= -1e-12).all()
    assert (np.diff(got_other, axis=1) >= -1e-12).all()
    assert (np.diff(got_survival, axis=1) <= 1e-12).all()


def test_zero_survival_returns_nan_and_out_of_grid_window_errors():
    adopt, other = make_curves(1)
    adopt[0, 1:] = 1.0 - other[0, 1:]
    got = conditional_curves(adopt, other, 1, h=1)
    assert all(np.isnan(curve).all() for curve in got)
    with pytest.raises(ValueError, match='supported'):
        conditional_curves(*make_curves(1), 61, h=30)


def test_product_outputs_marks_median_beyond_grid_as_censored():
    adopt, other = make_curves(1, rate=0.001)
    result = product_outputs(adopt, other, 0)
    assert list(result.columns) == ['p_adopt_next30', 'p_other_next30', 'p_still_next30',
                                    'median_remaining', 'remaining_censored']
    assert result.loc[0, 'remaining_censored']
    assert result.loc[0, 'median_remaining'] == '(90)+'


def test_tiers_have_expected_shares_and_boundary_groups():
    risk = np.arange(100, dtype=float)
    days = np.full(100, 14)
    days[0] = 6
    days[1] = 61
    tiers = assign_tier(risk, days, [0.15, 0.35], d_min=7, d_max=60)
    assert (tiers == 'attention').sum() == 15
    assert (tiers == 'moderate').sum() == 20
    assert tiers[0] == 'new'
    assert tiers[1] == 'long_stay'


def test_landmark_targets_keep_exact_cutoff_censoring_and_exclude_events_at_landmark():
    import pandas as pd

    labels = pd.DataFrame({'time': [37.0, 7.0, 20.0, 40.0, 20.0],
                           'event_type': [0, 1, 2, 1, 0]})
    keep, outcome = landmark_targets(labels, landmark=7, horizon=30)
    assert keep.tolist() == [True, False, True, True, False]
    assert outcome[keep].tolist() == [2, 1, 2]


def test_landmark_status_excludes_prior_exits_and_unknown_censored_rows():
    import pandas as pd

    labels = pd.DataFrame({'time': [7.0, 8.0, 6.0, 10.0], 'event_type': [0, 1, 2, 0]})
    assert landmark_status(labels, 7).tolist() == ['at_risk', 'at_risk', 'not_at_risk', 'at_risk']


def test_landmark_multiclass_brier_uses_three_competing_outcomes():
    import pandas as pd

    labels = pd.DataFrame({'time': [10.0, 10.0, 40.0], 'event_type': [1, 2, 0]})
    outputs = pd.DataFrame({'p_adopt_next30': [1.0, 0.0, 0.0],
                            'p_other_next30': [0.0, 1.0, 0.0],
                            'p_still_next30': [0.0, 0.0, 1.0]})
    result = score_landmark(labels, outputs, landmark=0, horizon=30)
    assert result['n'] == 3
    assert result['brier_multiclass'] == 0.0


def test_window_support_counts_landmark_risk_set_and_observed_window_events():
    import pandas as pd

    labels = pd.DataFrame({'time': [30.0, 10.0, 30.0, 20.0, 15.0, 0.0],
                           'event_type': [0, 0, 1, 2, 1, 1]})
    result = calculate_support(labels, 'validation', [0], min_at_risk=1, min_events_per_cause=1)[0]
    assert result['at_risk'] == 5
    assert result['adoption_events'] == 2
    assert result['other_exit_events'] == 1