import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eval_metrics as em
from src.data_io import DEFAULT_SRC, FEATURES, SRC, check_feature_names, load_train_validation, resolve_data_dir
from src.models.b0_lookup import GroupLookupCIF
from src.models.base import combine_cause_specific, curves_to_outputs, self_check
from src.models.ridge_days import RidgeDays


def frame(groups):
    """groups: list of (species, intake_type, n_adopted_day10, n_other_day20) -> (labels, raw)."""
    rows = []
    for species, intake_type, n_adopt, n_other in groups:
        rows += [(species, intake_type, 10.0, 1)] * n_adopt + [(species, intake_type, 20.0, 2)] * n_other
    raw = pd.DataFrame(rows, columns=['species', 'intake_type', 'time', 'event_type'])
    return raw[['time', 'event_type']], raw[['species', 'intake_type']]


class DataDirectoryTests(unittest.TestCase):
    def test_environment_variable_selects_data_directory(self):
        with patch.dict(os.environ, {'AUSTIN_DATA_DIR': '/tmp/austin-mounted'}):
            self.assertEqual(resolve_data_dir(), Path('/tmp/austin-mounted').resolve())

    def test_default_data_directory_preserves_repository_layout(self):
        with patch.dict(os.environ):
            os.environ.pop('AUSTIN_DATA_DIR', None)
            self.assertEqual(resolve_data_dir(), DEFAULT_SRC)


class GroupLookup(unittest.TestCase):
    def test_no_censoring_equals_group_share(self):
        labels, raw = frame([('Cat', 'A', 30, 30), ('Cat', 'B', 15, 45)])
        model = GroupLookupCIF(['species', 'intake_type'], ['species']).fit(None, labels, raw)
        cif1, _, _ = model.predict_curves(None, pd.DataFrame({'species': ['Cat', 'Cat'], 'intake_type': ['A', 'B']}))
        np.testing.assert_allclose(cif1[:, 90], [0.5, 0.25])

    def test_fallback_levels_and_usage_counts(self):
        labels, raw = frame([('Cat', 'A', 30, 30), ('Cat', 'B', 15, 45), ('Cat', 'C', 5, 5), ('Dog', 'D', 40, 15)])
        model = GroupLookupCIF(['species', 'intake_type'], ['species'], min_n=50).fit(None, labels, raw)
        query = pd.DataFrame({'species': ['Cat', 'Cat', 'Cat', 'Bird'], 'intake_type': ['A', 'C', 'Z', 'Q']})
        (cif1, _, _), usage = model.predict_curves_with_usage(query)
        self.assertEqual(usage, {'full': 1, 'fallback': 2, 'overall': 1})
        cat_cif1 = em.aalen_johansen_cif(*labels[raw.species == 'Cat'][['time', 'event_type']].T.to_numpy(), em.GRID)[0]
        np.testing.assert_allclose(cif1[1], cat_cif1)
        np.testing.assert_allclose(cif1[2], cat_cif1)
        np.testing.assert_allclose(cif1[3], em.aalen_johansen_cif(labels.time, labels.event_type, em.GRID)[0])


class Combine(unittest.TestCase):
    def test_matches_analytic_solution(self):
        t = em.GRID.astype(float)
        cif1, cif2, surv = combine_cause_specific(np.tile(0.02 * t, (2, 1)), np.tile(0.01 * t, (2, 1)))
        analytic = 2 / 3 * (1 - np.exp(-0.03 * t))
        for day in (30, 90):
            self.assertLess(abs(cif1[0, day] - analytic[day]), 0.01)
        self.assertLess(np.abs(cif1 + cif2 + surv - 1).max(), 0.02)

    def test_large_hazard_increment_stays_a_probability(self):
        L = np.full((1, 91), 5.0)
        L[0, 0] = 0
        cif1, cif2, surv = combine_cause_specific(L, 0.5 * L)
        self.assertLessEqual(max(cif1.max(), cif2.max()), 1.0)
        self.assertLess(np.abs(cif1 + cif2 + surv - 1).max(), 1e-12)


class Outputs(unittest.TestCase):
    def test_curves_to_outputs(self):
        cif1 = np.minimum(np.arange(91) * 0.01, 0.6)[None, :]
        out = curves_to_outputs(['e1'], cif1, 1 - cif1)
        self.assertAlmostEqual(out.p_adopt[0], 0.6)
        self.assertAlmostEqual(out.days_q50[0], 30)
        self.assertAlmostEqual(out.p_still_30[0], 0.7)

    def test_self_check_rejects_invalid_curves(self):
        cif1 = np.minimum(np.arange(91) * 0.01, 0.6)[None, :]
        self_check(cif1, 0 * cif1, 1 - cif1, 1e-9, name='ok')
        with self.assertRaises(ValueError):
            self_check(cif1, 0 * cif1, 1 - cif1 + 0.1, 0.02)
        with self.assertRaises(ValueError):
            self_check(cif1[:, ::-1], 0 * cif1, 1 - cif1, 1e-9)


class CoxOnSimulatedData(unittest.TestCase):
    @staticmethod
    def simulate(n, rng):
        x = rng.integers(0, 2, n)
        adopt = rng.exponential(1 / (0.02 * (1 + x)))
        other = rng.exponential(1 / 0.01, n)
        censor = rng.uniform(20, 150, n)
        time = np.minimum.reduce([adopt, other, censor])
        event = np.select([time == adopt, time == other], [1, 2], 0)
        X = np.column_stack([x, rng.normal(size=n)]).astype(float)
        return X, pd.DataFrame({'time': np.maximum(time, 0.5), 'event_type': event})

    def test_fit_select_predict(self):
        from src.models.cox_cr import CauseSpecificCox

        rng = np.random.default_rng(42)
        X, y = self.simulate(500, rng)
        X_tr, y_tr, X_va, y_va = X[:350], y[:350], X[350:], y[350:].reset_index(drop=True)
        model = CauseSpecificCox(log=lambda *a: None).fit(X_tr, y_tr)
        model.select_alpha(X_va, y_va, y_tr)
        self.assertIn(model.alpha_adopt, model.m_adopt.alphas_)
        self.assertIn(model.alpha_other, model.m_other.alphas_)
        coefs = model.coef_table(['x', 'noise']).set_index('feature')
        self.assertGreater(coefs.loc['x', 'coef_adopt'], 0)
        self_check(*model.predict_curves(X_va), tol_sum=0.02, name='sim')


class RidgeDaysTests(unittest.TestCase):
    def test_fit_uses_only_adopted_rows(self):
        X = np.arange(20, dtype=float).reshape(10, 2)
        labels = pd.DataFrame({
            'time': np.arange(1, 11, dtype=float),
            'event_type': [1, 0, 2, 1, 1, 0, 1, 2, 1, 1],
            'animal_id': [f'a{i}' for i in range(10)],
        })
        model = RidgeDays(alphas=(0.1, 1, 10)).fit(X, labels)
        self.assertEqual(model.n_train_, 6)

    def test_group_kfold_keeps_animals_together(self):
        X = np.arange(20, dtype=float).reshape(10, 2)
        labels = pd.DataFrame({
            'time': np.arange(1, 11, dtype=float),
            'event_type': np.ones(10, dtype=int),
            'animal_id': np.repeat([f'a{i}' for i in range(5)], 2),
        })
        model = RidgeDays(alphas=(1, 10, 100)).fit(X, labels)
        for train_idx, validation_idx in model.cv_splits_:
            train_animals = set(labels.animal_id.iloc[train_idx])
            validation_animals = set(labels.animal_id.iloc[validation_idx])
            self.assertTrue(train_animals.isdisjoint(validation_animals))

    def test_log1p_prediction_is_restored_to_days(self):
        np.testing.assert_allclose(RidgeDays.to_days([np.log1p(10)]), [10])


@unittest.skipUnless((SRC / 'X_train.npz').exists() and FEATURES.exists(), 'rebuilt matrices not available')
class RealData(unittest.TestCase):
    def test_load_and_leak_guards(self):
        (X_tr, y_tr, raw_tr), (X_va, y_va, raw_va) = load_train_validation()
        self.assertEqual((X_tr.shape[0], X_va.shape[0]), (len(y_tr), len(y_va)))
        self.assertEqual(X_tr.shape[1], X_va.shape[1])
        self.assertTrue(raw_tr.sex_unknown.dtype == bool)
        self.assertTrue(set(y_tr.animal_id).isdisjoint(y_va.animal_id))

    def test_feature_name_check(self):
        check_feature_names(['age__age_days_approx', 'month__intake_month_sin', 'cat__species_Cat'])
        for bad in ['event_type', 'cat__outcome_x', 'duration_days_snapshot', 'split', 'status_flag']:
            with self.assertRaises(ValueError):
                check_feature_names([bad])


if __name__ == '__main__':
    unittest.main(verbosity=2)
