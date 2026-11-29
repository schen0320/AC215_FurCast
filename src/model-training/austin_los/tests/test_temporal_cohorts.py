"""Tiny unittest fixtures only; no Austin data, model fitting, or network access."""
from copy import deepcopy
import unittest

import numpy as np
import pandas as pd

from los_cox.temporal_cohorts import (DEFAULT_PLAN, animal_disjoint_calibration,
                              recensor_asof, select_period)


def row(**updates):
    result = {'episode_id': 'episode', 'animal_id': 'A1',
              'prediction_time': '2025-01-01T00:00:00-06:00',
              'censor_cutoff': '2025-01-11T00:00:00-06:00',
              'event_type': 1, 'time': 3.0,
              'duration_days_snapshot': 3.0, 'event_cause_snapshot': 'adoption'}
    result.update(updates)
    return result


class AsOfTests(unittest.TestCase):
    def test_future_event_becomes_censored_and_input_unchanged(self):
        labels = pd.DataFrame([row()], index=[17])
        original = deepcopy(labels)
        got, audit = recensor_asof(labels, '2025-01-03T00:00:00-06:00')
        self.assertEqual(got.index.tolist(), [17])
        self.assertEqual(got.event_type.tolist(), [0])
        self.assertEqual(got.time.tolist(), [2.0])
        self.assertEqual(audit['observed_events_recensored_after_cutoff'], 1)
        pd.testing.assert_frame_equal(labels, original)
        self.assertEqual(got.duration_days_snapshot.tolist(), [3.0])
        self.assertEqual(got.event_cause_snapshot.tolist(), ['adoption'])

    def test_event_exactly_at_cutoff_is_known_and_competing_cause_is_preserved(self):
        labels = pd.DataFrame([row(event_type=2, time=2.0, duration_days_snapshot=2.0)])
        got, audit = recensor_asof(labels, '2025-01-03T00:00:00-06:00')
        self.assertEqual(got.event_type.tolist(), [2])
        self.assertEqual(got.time.tolist(), [2.0])
        self.assertEqual(audit['observed_events_known_by_cutoff'], 1)

    def test_original_censor_never_uses_snapshot_duration_or_cause(self):
        for future_trace in [0.1, -7.0, np.inf, np.nan, 'not a duration']:
            with self.subTest(trace=future_trace):
                labels = pd.DataFrame([row(event_type=0, time=10.0,
                                          duration_days_snapshot=future_trace,
                                          event_cause_snapshot='adoption')])
                got, audit = recensor_asof(labels, '2025-01-03T00:00:00-06:00')
                self.assertEqual(got.event_type.tolist(), [0])
                self.assertEqual(got.time.tolist(), [2.0])
                self.assertFalse(audit['original_censored_snapshot_duration_and_cause_used'])

    def test_orig_censored_earlier_followup_is_not_extended(self):
        labels = pd.DataFrame([row(event_type=0, time=1.0)])
        got, _ = recensor_asof(labels, '2025-01-06T00:00:00-06:00')
        self.assertEqual(got.time.tolist(), [1.0])

    def test_requested_cutoff_cannot_extend_original_source_observation(self):
        labels = pd.DataFrame([row(event_type=0, time=10.0)])
        got, audit = recensor_asof(labels, '2025-02-01T00:00:00-06:00')
        self.assertEqual(got.time.tolist(), [10.0])
        self.assertEqual(got.censor_cutoff.tolist(), ['2025-01-11T00:00:00-06:00'])
        self.assertEqual(audit['rows_source_cutoff_earlier_than_requested'], 1)

    def test_nonfinite_or_negative_observed_snapshot_duration_fails(self):
        for duration in [np.inf, -np.inf, np.nan, -0.1, 'unknown']:
            with self.subTest(duration=duration):
                with self.assertRaisesRegex(ValueError, 'duration_days_snapshot'):
                    recensor_asof(pd.DataFrame([row(duration_days_snapshot=duration)]),
                                  '2025-01-03T00:00:00-06:00')

    def test_invalid_source_time_or_event_fails(self):
        for updates in [{'time': 0}, {'time': -1}, {'time': np.nan},
                        {'event_type': 3}, {'event_type': 1.5}, {'event_type': True}]:
            with self.subTest(updates=updates):
                with self.assertRaises(ValueError):
                    recensor_asof(pd.DataFrame([row(**updates)]), '2025-01-03T00:00:00-06:00')

    def test_source_observed_event_after_source_censor_is_invalid(self):
        with self.assertRaisesRegex(ValueError, 'source censor_cutoff'):
            recensor_asof(pd.DataFrame([row(duration_days_snapshot=12, time=12)]),
                          '2025-01-20T00:00:00-06:00')

    def test_naive_or_missing_timestamps_fail(self):
        for field, value in [('cutoff', '2025-01-03'), ('prediction_time', '2025-01-01'),
                             ('censor_cutoff', '2025-01-11'), ('prediction_time', None)]:
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, 'timezone-aware'):
                    recensor_asof(pd.DataFrame([row(**({field: value} if field != 'cutoff' else {}))]),
                                  value if field == 'cutoff' else '2025-01-03T00:00:00-06:00')

    def test_admission_at_or_after_cutoff_excluded_preserving_other_indices(self):
        labels = pd.DataFrame([row(), row(prediction_time='2025-01-03T00:00:00-06:00'),
                               row(prediction_time='2025-01-04T00:00:00-06:00')], index=[3, 7, 9])
        got, audit = recensor_asof(labels, '2025-01-03T00:00:00-06:00')
        self.assertEqual(got.index.tolist(), [3])
        self.assertEqual(audit['excluded_intake_at_or_after_requested_cutoff'], 2)

    def test_short_observed_event_floor_is_capped_by_available_followup(self):
        labels = pd.DataFrame([row(time=.5, duration_days_snapshot=.1)])
        got, audit = recensor_asof(labels, '2025-01-01T04:48:00-06:00')  # .2 days
        self.assertEqual(got.event_type.tolist(), [1])
        self.assertAlmostEqual(got.time.iloc[0], .2)
        self.assertEqual(audit['known_event_floor_capped_by_followup'], 1)
        self.assertEqual(audit['output_times_below_half_day'], 1)

    def test_floored_future_event_does_not_count_as_observed(self):
        labels = pd.DataFrame([row(time=.5, duration_days_snapshot=.25)])
        got, _ = recensor_asof(labels, '2025-01-01T04:48:00-06:00')
        self.assertEqual(got.event_type.tolist(), [0])
        self.assertAlmostEqual(got.time.iloc[0], .2)

    def test_zero_duration_real_event_gets_positive_capped_floor(self):
        got, _ = recensor_asof(pd.DataFrame([row(time=.5, duration_days_snapshot=0.0)]),
                               '2025-01-01T00:01:00-06:00')
        self.assertEqual(got.event_type.tolist(), [1])
        self.assertAlmostEqual(got.time.iloc[0], 1 / 1440)

    def test_original_censor_floor_is_also_capped(self):
        got, _ = recensor_asof(pd.DataFrame([row(event_type=0, time=.5)]),
                               '2025-01-01T04:48:00-06:00')
        self.assertEqual(got.event_type.tolist(), [0])
        self.assertAlmostEqual(got.time.iloc[0], .2)

    def test_spring_dst_uses_47_elapsed_hours_not_two_calendar_days(self):
        labels = pd.DataFrame([row(prediction_time='2025-03-08T12:00:00-06:00',
                                   censor_cutoff='2025-03-20T12:00:00-05:00',
                                   duration_days_snapshot=2, time=2)])
        got, _ = recensor_asof(labels, '2025-03-10T12:00:00-05:00')
        self.assertEqual(got.event_type.tolist(), [0])
        self.assertAlmostEqual(got.time.iloc[0], 47 / 24)

    def test_fall_dst_uses_49_elapsed_hours_and_knows_48_hour_event(self):
        labels = pd.DataFrame([row(prediction_time='2025-11-01T12:00:00-05:00',
                                   censor_cutoff='2025-11-20T12:00:00-06:00',
                                   duration_days_snapshot=2, time=2)])
        got, _ = recensor_asof(labels, '2025-11-03T12:00:00-06:00')
        self.assertEqual(got.event_type.tolist(), [1])
        self.assertEqual(got.time.tolist(), [2.0])

    def test_empty_cohort_returns_aggregate_zero_and_keeps_columns(self):
        labels = pd.DataFrame([row()]).iloc[:0]
        got, audit = recensor_asof(labels, DEFAULT_PLAN['main_fit_asof'])
        self.assertTrue(got.empty)
        self.assertEqual(got.columns.tolist(), labels.columns.tolist())
        self.assertEqual(audit['retained_rows'], 0)

    def test_source_censor_not_after_retained_intake_fails(self):
        with self.assertRaisesRegex(ValueError, 'precede'):
            recensor_asof(pd.DataFrame([row(censor_cutoff='2025-01-01T00:00:00-06:00')]),
                          '2025-01-03T00:00:00-06:00')


class PeriodAndIdentityTests(unittest.TestCase):
    def test_half_open_period_bounds_keep_indices_and_do_not_change_input(self):
        labels = pd.DataFrame([row(prediction_time=x) for x in
            ['2025-07-31T23:59:59-05:00', DEFAULT_PLAN['inner_fit_asof'],
             '2025-09-30T23:59:59-05:00', DEFAULT_PLAN['main_fit_asof']]], index=[1, 4, 8, 12])
        original = labels.copy(deep=True)
        got = select_period(labels, DEFAULT_PLAN['inner_fit_asof'], DEFAULT_PLAN['main_fit_asof'])
        self.assertEqual(got.index.tolist(), [4, 8])
        self.assertEqual(select_period(labels, end=DEFAULT_PLAN['inner_fit_asof']).index.tolist(), [1])
        self.assertEqual(select_period(labels, start=DEFAULT_PLAN['main_fit_asof']).index.tolist(), [12])
        pd.testing.assert_frame_equal(labels, original)

    def test_invalid_period_bounds_fail(self):
        for start, end in [('2025-08-01', DEFAULT_PLAN['main_fit_asof']),
                           (DEFAULT_PLAN['main_fit_asof'], DEFAULT_PLAN['inner_fit_asof']),
                           (DEFAULT_PLAN['inner_fit_asof'], DEFAULT_PLAN['inner_fit_asof'])]:
            with self.subTest(start=start, end=end):
                with self.assertRaises(ValueError):
                    select_period(pd.DataFrame([row()]), start, end)

    def test_only_calibration_changes_no_animal_dedup_no_prefix_guess(self):
        fit = pd.DataFrame([row(animal_id='A1')], index=[17])
        calibration = pd.DataFrame([row(animal_id=x) for x in ['A1', 'A2', 'A2', '1']], index=[20, 21, 22, 23])
        old_fit, old_cal = fit.copy(deep=True), calibration.copy(deep=True)
        got, audit = animal_disjoint_calibration(calibration, fit)
        self.assertEqual(got.index.tolist(), [21, 22, 23])
        self.assertEqual(got.animal_id.tolist(), ['A2', 'A2', '1'])
        self.assertEqual(audit['excluded_calibration_rows_seen_in_fit'], 1)
        self.assertEqual(audit['retained_calibration_animals'], 2)
        pd.testing.assert_frame_equal(fit, old_fit)
        pd.testing.assert_frame_equal(calibration, old_cal)

    def test_missing_or_blank_animal_ids_fail(self):
        for value in [None, '', '  ']:
            with self.subTest(value=value):
                for invalid_fit in [True, False]:
                    good = pd.DataFrame([row()])
                    bad = pd.DataFrame([row(animal_id=value)])
                    with self.assertRaises(ValueError):
                        animal_disjoint_calibration(good if invalid_fit else bad,
                                                    bad if invalid_fit else good)

    def test_empty_fit_keeps_all_calibration_rows(self):
        calibration = pd.DataFrame([row()], index=[9])
        got, audit = animal_disjoint_calibration(calibration, calibration.iloc[:0])
        self.assertEqual(got.index.tolist(), [9])
        self.assertEqual(audit['fit_animals'], 0)


if __name__ == '__main__':
    unittest.main()
