"""Small synthetic tests only. No real data/model artifacts are opened."""
import pickle
from types import SimpleNamespace
import unittest
import warnings

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal
from sksurv.linear_model import CoxnetSurvivalAnalysis
from sksurv.util import Surv

from los_cox import eval_metrics as em
from los_cox.models.base import combine_cause_specific
from los_cox.models.cox_cr import CauseSpecificCox
from los_cox.models.recalibrated_cox import (FixedBaselineCox, clone_with_recent_baseline,
                            extract_fixed_cox, fit_breslow, hash_coefficients,
                            riskset_support)


class FixedBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(17)
        cls.X = rng.normal(size=(24, 3)) + np.array([2.0, -3.0, 5.0])
        cls.time = np.array([.5, .5, 1, 1, 2, 2, 3, 3, 5, 5, 8, 8,
                             12, 12, 20, 20, 30, 30, 45, 45, 60, 80, 100, 120.])
        cls.event = np.array([1, 2, 0, 1, 2, 0, 1, 2, 0, 1, 2, 0,
                              1, 2, 0, 1, 2, 0, 1, 2, 0, 1, 0, 0])
        cls.native = CauseSpecificCox(log=lambda *_: None)
        for cause, code in (("adopt", 1), ("other", 2)):
            fitted = CoxnetSurvivalAnalysis(alphas=[.03, .01], l1_ratio=.1,
                                            fit_baseline_model=True, max_iter=100000, tol=1e-9)
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                fitted.fit(cls.X, Surv.from_arrays(cls.event == code, cls.time))
            setattr(cls.native, "m_" + cause, fitted)
            setattr(cls.native, "alpha_" + cause, float(fitted.alphas_[1]))
        cls.fixed = extract_fixed_cox(cls.native)

    def test_manual_tied_breslow_risk_sets(self):
        # At t=1 all risks 1+2+3+4 remain; two events =>2/10.
        # t=2 has risks3+4; one event =>1/7; t=5 only a late censor.
        times, baseline = fit_breslow(np.log([1., 2., 3., 4.]), [1, 1, 2, 5], [1, 1, 1, 0])
        assert_array_equal(times, [1, 2, 5])
        assert_allclose(baseline, [.2, .2 + 1/7, .2 + 1/7], rtol=1e-14)

    def test_censor_tied_with_event_remains_in_denominator(self):
        times, baseline = fit_breslow(np.zeros(4), [1, 1, 2, 4], [1, 0, 1, 0])
        assert_allclose(baseline, [.25, .75, .75], atol=1e-15)

    def test_extract_exact_path_coefficients_and_offsets(self):
        self.assertGreater(np.abs(self.fixed.offsets).max(), .01)
        for k, cause in enumerate(("adopt", "other")):
            native = getattr(self.native, "m_" + cause)
            assert_array_equal(self.fixed.coefs[k], native.coef_[:, 1])
            assert_array_equal(self.fixed.offsets[k], native.offset_[1])
            assert_allclose(self.fixed.linear_predictors(self.X)[:, k],
                            native.predict(self.X, alpha=native.alphas_[1]), atol=1e-14)

    def test_native_baseline_curve_parity_with_ties_and_late_censor(self):
        expected = self.native.predict_curves(self.X)
        for actual, original in zip(self.fixed.predict_curves(self.X), expected):
            assert_allclose(actual, original, rtol=1e-13, atol=1e-14)

    def test_refit_training_baseline_equals_native_without_beta_fit(self):
        recal = clone_with_recent_baseline(self.fixed, self.X, self.time, self.event)
        for actual, native in zip(recal.baselines, self.fixed.baselines):
            assert_array_equal(actual[0], native[0])
            assert_allclose(actual[1], native[1], rtol=2e-13, atol=1e-14)
        self.assertEqual(hash_coefficients(recal), hash_coefficients(self.fixed))

    def test_single_alpha_and_wrapper_extraction(self):
        single = SimpleNamespace()
        for cause in ("adopt", "other"):
            native = getattr(self.native, "m_" + cause)
            one = SimpleNamespace(alphas_=native.alphas_[1:], coef_=native.coef_[:, 1:],
                                  offset_=native.offset_[1:], normalize=False,
                                  _baseline_models=native._baseline_models[1:])
            one._get_baseline_model = lambda alpha, b=one._baseline_models[0]: b
            setattr(single, "m_" + cause, one)
        extracted = extract_fixed_cox(SimpleNamespace(model=single))
        self.assertEqual(extracted.coefficient_hash(), self.fixed.coefficient_hash())

    def test_multi_path_requires_explicit_exact_alpha(self):
        unselected = SimpleNamespace(m_adopt=self.native.m_adopt, m_other=self.native.m_other)
        with self.assertRaises(ValueError):
            extract_fixed_cox(unselected)
        unselected.alpha_adopt = .023
        unselected.alpha_other = .01
        with self.assertRaises(ValueError):
            extract_fixed_cox(unselected)

    def test_offset_shift_cancels_in_reestimated_hazard(self):
        shifted = FixedBaselineCox(self.fixed.coefs, self.fixed.offsets + [2., -1.],
                                   self.fixed.alphas, self.fixed.baselines)
        a = clone_with_recent_baseline(self.fixed, self.X, self.time, self.event)
        b = clone_with_recent_baseline(shifted, self.X, self.time, self.event)
        self.assertNotEqual(a.coefficient_hash(), b.coefficient_hash())
        for ah, bh in zip(a.cumulative_hazards(self.X), b.cumulative_hazards(self.X)):
            assert_allclose(ah, bh, rtol=2e-13, atol=1e-14)

    def test_probability_monotonicity_sum_and_pickle_reload(self):
        model = clone_with_recent_baseline(self.fixed, self.X[::2], self.time[::2], self.event[::2])
        curves = model.predict_curves(self.X)
        for curve in curves:
            self.assertEqual(curve.shape, (24, 91))
            self.assertTrue(np.isfinite(curve).all())
            self.assertTrue(((curve >= -1e-14) & (curve <= 1+1e-14)).all())
        self.assertTrue((np.diff(curves[0], axis=1) >= -1e-14).all())
        self.assertTrue((np.diff(curves[1], axis=1) >= -1e-14).all())
        self.assertTrue((np.diff(curves[2], axis=1) <= 1e-14).all())
        assert_allclose(sum(curves), 1., atol=2e-14)
        loaded = pickle.loads(pickle.dumps(model))
        self.assertEqual(loaded.coefficient_hash(), model.coefficient_hash())
        self.assertFalse(loaded.coefs.flags.writeable)
        self.assertFalse(loaded.baselines[0][1].flags.writeable)
        for actual, expected in zip(loaded.predict_curves(self.X), curves):
            assert_array_equal(actual, expected)

    def test_support_ties_at_risk_and_unsupported_tail(self):
        support = riskset_support(self.fixed, self.X[:4], [1, 1, 2, 4], [1, 0, 2, 0], min_at_risk=2)
        self.assertEqual(support.shape[0], 182)
        a = support[support.cause == 'adopt'].set_index('day')
        self.assertEqual(a.loc[1, 'n_at_risk'], 4)
        self.assertEqual(a.loc[1, 'events_at_time'], 1)
        self.assertTrue(a.loc[1, 'supported'])
        self.assertFalse(a.loc[0, 'supported'])  # No observed cause event yet.
        self.assertFalse(a.loc[4, 'minimum_riskset_met'])
        self.assertFalse(a.loc[5, 'known_followup_support'])
        self.assertFalse(a.loc[90, 'supported'])

    def test_zero_event_cause_has_zero_baseline_and_no_support(self):
        recal = clone_with_recent_baseline(self.fixed, self.X[:4], [1, 2, 3, 4], [1, 1, 0, 0])
        assert_array_equal(recal.baselines[1][1], 0.)
        self.assertFalse(recal.support_.loc[recal.support_.cause == 'other', 'supported'].any())

    def test_step_before_first_time_and_constant_tail(self):
        model = FixedBaselineCox([[0.], [0.]], [0., 0.], [.1, .2],
                                 (([2., 5.], [.2, .4]), ([3., 6.], [.1, .3])))
        first, second = model.cumulative_hazards([[1.]])
        assert_array_equal(first[0, :2], 0.)
        self.assertEqual(first[0, 2], .2)
        self.assertEqual(first[0, 90], .4)
        self.assertEqual(second[0, 90], .3)

    def test_hash_covers_beta_offset_alpha_and_input_copies(self):
        base = self.fixed.coefficient_hash()
        for field in ('coefs', 'offsets', 'alphas'):
            values = {k: np.array(getattr(self.fixed, k), copy=True) for k in ('coefs', 'offsets', 'alphas')}
            values[field].flat[0] += .01
            changed = FixedBaselineCox(**values, baselines=self.fixed.baselines)
            self.assertNotEqual(changed.coefficient_hash(), base)
        with self.assertRaises(ValueError):
            self.fixed.coefs[0, 0] = 999

    def test_invalid_inputs_fail_without_silent_clipping(self):
        for time, event in [([0, 2], [1, 0]), ([1, np.nan], [1, 0]), ([1, 2], [3, 0])]:
            with self.assertRaises(ValueError):
                clone_with_recent_baseline(self.fixed, self.X[:2], time, event)
        with self.assertRaises(ValueError):
            fit_breslow([1000.], [1.], [True])
        with self.assertRaises(ValueError):
            fit_breslow([709.7, 709.7], [1., 2.], [True, False])
        with self.assertRaises(ValueError):
            self.fixed.predict_curves([[np.nan] * 3])
        with self.assertRaises(ValueError):
            riskset_support(self.fixed, self.X, self.time, self.event, min_at_risk=0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
