"""Landmark label rule: adopted / competing exit / censored in window / still in care / left before d."""
import numpy as np
import pandas as pd
import pytest

from los_cox.data import Split, assert_disjoint
from los_cox.landmark import landmark_labels, stack_landmarks

D, H = 10, 30
#                  adopted  competing  censored-in-window  still-in-care  left-before-d
TIME = np.array([25.0,     35.0,      20.0,               60.0,          5.0])
EVENT = np.array([1,       2,         0,                  0,             1])


def test_five_cases():
    at_risk, label = landmark_labels(TIME, EVENT, D, H)
    assert at_risk.tolist() == [True, True, True, True, False]
    assert label[0] == 1.0          # adopted at day 25, inside (10, 40]
    assert label[1] == 0.0          # transfer at day 35, inside the window -> negative
    assert np.isnan(label[2])       # censored at day 20 before 40 with no event -> excluded
    assert label[3] == 0.0          # still in care at day 40 (censored later) -> negative
    assert np.isnan(label[4])       # left at day 5, not at risk at day 10


def test_window_edges():
    _, label = landmark_labels([40.0, 40.0, 40.5, 10.0], [1, 0, 1, 1], D, H)
    assert label[0] == 1.0          # adoption exactly at d + h is inside the window
    assert np.isnan(label[1])       # censored exactly at d + h: not observed past the window -> excluded
    assert label[2] == 0.0          # adoption after the window -> negative
    assert np.isnan(label[3])       # time == d is not at risk (time > d required)


def _split(ids, animals):
    n = len(ids)
    labels = pd.DataFrame({'episode_id': ids, 'animal_id': animals, 'time': TIME[:n], 'event_type': EVENT[:n]})
    raw = pd.DataFrame({'age_days_approx': [100.0, np.nan, 300.0, 400.0, 500.0][:n]})
    return Split(np.zeros((n, 2)), labels, raw, feature_names=['a', 'b'])


def test_stack_landmarks_adds_landmark_features():
    X, y, days, stats = stack_landmarks(_split(list('abcde'), [1, 2, 3, 4, 5]), [0, D], H)
    assert X.shape[1] == 4 and set(days) == {0, D}
    rows_d = X[days == D]
    assert (rows_d[:, 2] == D).all()                         # landmark_day column
    assert rows_d[0, 3] == 100.0 + D and np.isnan(rows_d[1, 3])  # age at landmark; NaN when intake age missing
    assert stats[f'd{D}'] == {'n_at_risk': 4, 'n': 3, 'n_excluded_censored': 1, 'n_pos': 1, 'pos_rate': 1 / 3}


@pytest.mark.parametrize('column, second', [('episode_id', (list('xyc'), [7, 8, 9])),
                                            ('animal_id', (list('xyz'), [7, 8, 3]))])
def test_assert_disjoint_catches_overlap(column, second):
    with pytest.raises(ValueError, match=column):
        assert_disjoint({'train': _split(list('abc'), [1, 2, 3]), 'validation': _split(*second)})
