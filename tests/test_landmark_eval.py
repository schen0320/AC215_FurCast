import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.run_landmark_eval import (cluster_bootstrap_cindex, evaluate_landmark,
                                       landmark_subset)
from scripts.run_tier_snapshot_eval import (active_snapshot_cohort, cluster_bootstrap_aj,
                                            evaluate_tier_calibration)


def test_landmark_subset_uses_strict_time_greater_than_d_and_shifts_clock():
    labels = pd.DataFrame({'time': [7.0, 7.5, 20.0], 'event_type': [1, 2, 0]})
    keep, shifted = landmark_subset(labels, 7)
    assert keep.tolist() == [False, True, True]
    assert shifted.time.tolist() == [0.5, 13.0]


def test_landmark_metrics_include_two_cindices_and_subgroup_assertions():
    rng = np.random.default_rng(31)
    n = 240
    train = pd.DataFrame({'time': rng.uniform(1, 80, n), 'event_type': rng.integers(0, 3, n)})
    validation = pd.DataFrame({'time': rng.uniform(1, 80, n), 'event_type': rng.integers(0, 3, n)})
    raw = pd.DataFrame({'intake_type': np.where(np.arange(n) % 2, 'Stray', 'Surrender'),
                        'animal_id': [f'a{i}' for i in range(n)]})
    survival = np.tile(np.exp(-0.02 * np.arange(91)), (n, 1))
    adopt = 0.6 * (1 - survival)
    other = 0.4 * (1 - survival)
    predictions = {name: {'cif_adopt': adopt, 'cif_other': other}
                   for name in ('population_average', 'lookup', 'cs_cox')}
    rows = evaluate_landmark(train, validation, raw, predictions, d=7, horizon=30, n_boot=30, seed=3)
    assert len(rows) == 3
    assert {'c_index_adopt', 'c_index_adopt_ci_lower', 'c_index_adopt_ci_upper',
            'c_index_any_exit', 'c_index_any_exit_ci_lower', 'c_index_any_exit_ci_upper',
            'citl_still', 'G_30', 'brier_still', 'bss_mean'} <= rows[0].keys()
    assert all(row['n_validation'] == int((validation.time > 7).sum()) for row in rows)
    assert all(row['n_adopt'] + row['n_other'] + row['n_still'] +
               row['n_censored_before_horizon'] == row['n_validation'] for row in rows)


def test_cluster_bootstrap_cindex_returns_ordered_95_percent_interval():
    n = 80
    risk = np.linspace(0.01, 0.99, n)
    time = 40 * (1 - risk) + 1
    event = np.ones(n, dtype=bool)
    animals = np.array([f'animal-{index}' for index in range(n)])
    low, high = cluster_bootstrap_cindex(time, event, risk, animals, time, event,
                                         tau=30, n_boot=40, seed=8)
    assert 0 <= low <= high <= 1


def test_cluster_bootstrap_aj_point_matches_shared_estimator():
    import eval_metrics as em

    time = np.array([2.0, 5.0, 8.0, 30.0, 40.0])
    event = np.array([1, 2, 1, 0, 2])
    animals = np.array(['a', 'b', 'c', 'd', 'e'])
    point, lower, upper = cluster_bootstrap_aj(time, event, animals, horizon=30, n_boot=100, seed=3)
    expected = np.array([curve[0] for curve in em.aalen_johansen_cif(time, event, [30])])
    np.testing.assert_allclose(point, expected)
    assert np.isfinite(lower).all() and np.isfinite(upper).all()
    assert np.all(lower <= upper)


def test_snapshot_cohort_uses_latest_active_episode_and_excludes_ineligible_rows():
    labels = pd.DataFrame({
        'episode_id': ['a-old', 'a-new', 'b-exited', 'crossing'],
        'animal_id': ['a', 'a', 'b', 'c'],
        'split': ['train', 'validation', 'train', 'excluded'],
        'split_exclusion_reason': ['', '', '', 'animal_crosses_time_boundary'],
        'prediction_time': ['2026-02-01T00:00:00-06:00', '2026-02-20T00:00:00-06:00',
                            '2026-02-10T00:00:00-06:00', '2026-02-01T00:00:00-06:00'],
        'outcome_time': [None, None, '2026-02-28T00:00:00-06:00', None],
    })
    cohort = active_snapshot_cohort(labels, pd.Timestamp('2026-03-01', tz='America/Chicago'))
    assert cohort.episode_id.tolist() == ['a-new']
    assert cohort.days_in_shelter.tolist() == [9]


def test_tier_calibration_counts_events_after_landmark_with_shifted_time():
    labels = pd.DataFrame({'time': [10, 11, 12, 13, 14, 20, 35, 50, 60],
                           'event_type': [1, 1, 2, 1, 2, 0, 1, 2, 0]})
    raw = pd.DataFrame({'animal_id': [f'a{i}' for i in range(len(labels))]})
    survival = np.tile(np.exp(-0.02 * np.arange(91)), (len(labels), 1))
    curves = {name: (0.6 * (1 - survival), 0.4 * (1 - survival))
              for name in ('population_average', 'lookup', 'cs_cox')}
    result = evaluate_tier_calibration(labels, raw, curves, [7], 30, 12, 60, [0.15, 0.35], 20, 9)
    assert result.prediction_origin_day.unique().tolist() == [0]
    assert result.n_adopt_by_horizon.unique().tolist() == [3]
    assert result.n_other_by_horizon.unique().tolist() == [2]