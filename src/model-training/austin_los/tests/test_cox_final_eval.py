"""Tiny synthetic scoring/guard tests; no real split or fitted artifact is read."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from los_cox import eval_metrics as em
from los_cox.data import Split
from los_cox.models.base import combine_cause_specific
from los_cox.scripts.cox_final_eval import evaluate_cox_model
from los_cox_data.furcast_data import AAC_FEATURES


class ToyPreprocessor:
    feature_names_in_ = np.array(AAC_FEATURES)

    def get_feature_names_out(self):
        return np.array(['age', 'month'])

    def transform(self, raw):
        return raw[['age_days_approx', 'intake_month']].to_numpy(float)


class ToyCox:
    def __init__(self):
        self.calls = 0

    def predict_curves(self, X, raw=None):
        self.calls += 1
        risk = np.exp(np.asarray(X)[:, 0] / 100.)
        h1 = risk[:, None] * .02 * em.GRID
        h2 = np.tile(.01 * em.GRID, (len(X), 1))
        return combine_cause_specific(h1, h2)


def synthetic():
    n = 8
    labels = pd.DataFrame({'episode_id': [f'synthetic-eval-{i}' for i in range(n)],
                           'animal_id': [f'eval-animal-{i}' for i in range(n)],
                           'matrix_row': np.arange(n), 'time': [2., 15., 31., 45., 61., 80., 100., 120.],
                           'event_type': [1, 2, 1, 0, 2, 1, 0, 1]})
    raw = labels.copy()
    for column, value in {'species': 'Dog', 'intake_type': 'Stray', 'intake_condition': 'Normal',
                           'sex_at_intake': 'Male', 'breed_at_intake': 'Unknown',
                           'color_at_intake': 'Unknown', 'intake_month': 1}.items():
        raw[column] = value
    raw['age_days_approx'] = np.arange(n, dtype=float) + 1
    pre = ToyPreprocessor()
    split = Split(pre.transform(raw), labels, raw, ['age', 'month'])
    ref_labels = pd.DataFrame({'episode_id': [f'ref-{i}' for i in range(12)],
                              'animal_id': [f'ref-animal-{i}' for i in range(12)],
                              'time': np.arange(12) * 20. + 5., 'event_type': [1, 2, 0] * 4})
    reference = Split(np.empty((12, 2)), ref_labels, pd.DataFrame(index=range(12)), ['age', 'month'])
    return pre, split, reference


class CoxFinalEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.pre, self.split, self.ref = synthetic()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)/'aggregates'

    def test_generic_validation_aggregates_and_no_row_records(self):
        sink = {}
        result = evaluate_cox_model(ToyCox(), self.pre, self.split, self.ref, self.out, prediction_sink=sink)
        self.assertEqual(result['status'], 'evaluated')
        self.assertEqual(result['split_name'], 'validation')
        self.assertEqual(result['metrics']['d0']['n_at_risk'], 8)
        self.assertEqual(result['metrics']['d30']['n_at_risk'], 6)
        self.assertEqual(result['metrics']['d0']['brier_conditional_still_to_day90']['n'], 8)
        self.assertTrue(result['metrics']['d30']['api_matrix_product_parity'])
        self.assertFalse(result['individual_predictions_written'])
        self.assertEqual({p.name for p in self.out.iterdir()}, {'metrics.json', 'deciles_d0.csv', 'deciles_d30.csv'})
        self.assertNotIn('synthetic-eval-', (self.out/'metrics.json').read_text())
        self.assertEqual(set(sink), {'d0', 'd30'})
        self.assertEqual(set(sink['d0']), {'median', 'bound', 'inside', 'beyond', 'ranked'})
        self.assertEqual(sink['d0']['median'].shape, (8,))
        self.assertEqual(sink['d30']['median'].shape, (6,))
        sink['d0']['median'][0] = 999
        self.assertNotEqual(sink['d0']['ranked'][0], 999)
        self.assertNotIn('prediction_sink', (self.out/'metrics.json').read_text())

    def test_explicit_test_metadata_only_no_split_loading(self):
        # This is the same tiny synthetic object, not a real held-out dataset.
        result = evaluate_cox_model(ToyCox(), self.pre, self.split, self.ref, self.out, split_name='test')
        self.assertEqual(result['split_name'], 'test')

    def test_c_index_receives_same_full_reference_at_each_landmark(self):
        with patch('los_cox.scripts.cox_final_eval.em.c_index_ipcw', wraps=em.c_index_ipcw) as metric:
            evaluate_cox_model(ToyCox(), self.pre, self.split, self.ref, self.out)
        self.assertEqual(metric.call_count, 2)
        for call, d in zip(metric.call_args_list, (0, 30)):
            expected = self.ref.labels.loc[self.ref.labels.time > d, 'time'].to_numpy() - d
            np.testing.assert_array_equal(call.args[3], expected)
            self.assertEqual(call.kwargs['tau'], 90-d)

    def test_row_permutation_rejected_before_prediction(self):
        self.split.raw = self.split.raw.iloc[::-1].reset_index(drop=True)
        model = ToyCox()
        with self.assertRaisesRegex(ValueError, 'episode order'):
            evaluate_cox_model(model, self.pre, self.split, self.ref, self.out)
        self.assertEqual(model.calls, 0)

    def test_feature_order_and_transform_mismatch_rejected(self):
        self.split.feature_names = ['month', 'age']
        with self.assertRaisesRegex(ValueError, 'encoded feature order'):
            evaluate_cox_model(ToyCox(), self.pre, self.split, self.ref, self.out)
        self.split.feature_names = ['age', 'month']
        self.split.X[0, 0] += 1
        with self.assertRaisesRegex(ValueError, 'differs from the saved matrix'):
            evaluate_cox_model(ToyCox(), self.pre, self.split, self.ref, self.out)

    def test_existing_output_preserved(self):
        self.out.mkdir()
        sentinel = self.out/'keep.txt'
        sentinel.write_text('keep')
        with self.assertRaises(FileExistsError):
            evaluate_cox_model(ToyCox(), self.pre, self.split, self.ref, self.out)
        self.assertEqual(sentinel.read_text(), 'keep')

    def test_invalid_curve_is_not_dropped_or_scored(self):
        class Invalid(ToyCox):
            def predict_curves(self, X, raw=None):
                curves = super().predict_curves(X)
                curves[0][0, 5] = np.nan
                return curves
        with self.assertRaisesRegex(ValueError, 'finite probabilities'):
            evaluate_cox_model(Invalid(), self.pre, self.split, self.ref, self.out)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
