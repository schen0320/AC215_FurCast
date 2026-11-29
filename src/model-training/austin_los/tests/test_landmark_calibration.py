"""Calibration must estimate adoption incidence, not a selected complete-case fraction."""
import numpy as np
import pandas as pd
import pytest

from los_cox.data import Split
from los_cox.evaluate import landmark_calibration, landmark_calibration_figure


def split(time, event):
    labels = pd.DataFrame({'time': time, 'event_type': event})
    return Split(np.zeros((len(labels), 1)), labels, pd.DataFrame(index=labels.index))


def test_censored_animal_stays_in_calibration_risk_set():
    data = split([1, 2, 3, 4], [1, 0, 2, 1])
    table = landmark_calibration(np.full(4, .5), data, d=0, h=3)
    assert table.loc[0, 'observed'] == pytest.approx(.25)  # complete cases would give 1/3
    assert table.loc[0, 'n'] == 4
    assert table.loc[0, 'n_window_censored'] == 1
    assert table.loc[0, 'horizon_supported']


def test_landmark_uses_shifted_clock_and_excludes_departures_at_d():
    data = split([10, 11, 12, 13, 14], [1, 1, 0, 2, 1])
    table = landmark_calibration(np.full(5, .5), data, d=10, h=3)
    assert table.loc[0, 'observed'] == pytest.approx(.25)
    assert table.loc[0, 'n'] == 4


def test_no_censoring_matches_observed_fraction():
    data = split([1, 2, 3, 4], [1, 2, 1, 1])
    table = landmark_calibration(np.full(4, .5), data, d=0, h=3)
    assert table.loc[0, 'observed'] == pytest.approx(.5)
    assert table.loc[0, 'n_window_censored'] == 0


def test_each_bin_uses_its_own_risk_set():
    data = split([1, 2, 3, 4, 1, 2, 3, 4], [1, 0, 2, 1, 2, 0, 1, 1])
    table = landmark_calibration(np.array([.2]*4 + [.8]*4), data, d=0, h=3, n_bins=2)
    assert table.n.tolist() == [4, 4]
    assert table.observed.tolist() == pytest.approx([.25, .375])


def test_all_censored_before_horizon_is_flagged_unsupported():
    table = landmark_calibration(np.full(40, .5), split([2]*40, [0]*40), d=0, h=30)
    assert not table.loc[0, 'horizon_supported']
    assert table.loc[0, 'unreliable']


def test_all_observed_exits_support_horizon_even_after_last_exit():
    table = landmark_calibration(np.full(40, .5), split([2]*40, [1, 2]*20), d=0, h=30)
    assert table.loc[0, 'horizon_supported']
    assert not table.loc[0, 'unreliable']


def test_empty_risk_set_still_has_plot_schema():
    table = landmark_calibration(np.array([.5]), split([1], [1]), d=2, h=30)
    assert table.empty
    fig = landmark_calibration_figure(table, 2, 30, 'empty')
    import matplotlib.pyplot as plt
    plt.close(fig)


@pytest.mark.parametrize('p', [[float('nan')], [1.1], [-.1]])
def test_bad_predictions_are_not_silently_dropped(p):
    with pytest.raises(ValueError, match='finite probabilities'):
        landmark_calibration(np.array(p), split([5], [1]), d=0, h=30)
