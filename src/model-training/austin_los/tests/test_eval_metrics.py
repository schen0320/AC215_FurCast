import sys
import unittest
import warnings
from unittest.mock import patch
from pathlib import Path
import numpy as np
import pandas as pd

from los_cox import eval_metrics as em
from los_cox.scripts.run_eval import step8_checks
from los_cox.scripts import run_eval


def test_ridge_diagnostics_uses_only_adopted_only_comparator():
    labels = pd.DataFrame({'time': [10., 20., 30.], 'event_type': [1, 1, 2]})
    raw = pd.DataFrame({'intake_type': ['Stray'] * 3})
    with patch.object(run_eval, 'ridge_days_plot'), patch.object(run_eval, 'load_cif', return_value=None):
        result = run_eval.ridge_days_diagnostics(
            labels, raw, np.ones(3, dtype=bool), np.array([12., 18., 25.]),
        )
    assert result['days']['n'] == 2
    assert result['days']['mae'] == 2.
    assert 'complete_followup_diagnostic' not in result


class AalenJohansen(unittest.TestCase):
    def test_no_censoring(self):
        cif1, _, _ = em.aalen_johansen_cif([1, 2, 3, 4], [1, 2, 1, 1], [1, 2, 3, 4])
        np.testing.assert_allclose(cif1, [0.25, 0.25, 0.5, 0.75])

    def test_with_censoring(self):
        cif1, _, _ = em.aalen_johansen_cif([1, 2, 3], [1, 0, 1], [1, 3])
        np.testing.assert_allclose(cif1, [1 / 3, 1.0])

    def test_identity(self):
        rng = np.random.default_rng(215)
        time = np.round(rng.exponential(30, 200), 0) + 1  # rounding creates ties
        event = rng.integers(0, 3, 200)
        cif1, cif2, surv = em.aalen_johansen_cif(time, event, em.GRID)
        self.assertLess(np.abs(cif1 + cif2 + surv - 1).max(), 1e-12)

    def test_before_first_event_and_grid_zero(self):
        cif1, cif2, surv = em.aalen_johansen_cif([5, 6], [1, 2], [0, 4])
        np.testing.assert_allclose(cif1, 0)
        np.testing.assert_allclose(surv, 1)


class CensoringKM(unittest.TestCase):
    def test_exit_leaves_risk_set_before_censoring_at_tie(self):
        # at t=2 one censoring and one exit: risk set for censoring is 2 (not 3)
        G, _ = em.censoring_km([1, 2, 2, 3], [1, 0, 1, 1])
        self.assertAlmostEqual(G(2), 0.5)

    def test_floor_warns(self):
        G, _ = em.censoring_km([1, 2, 3], [0, 0, 0])
        with self.assertWarns(UserWarning):
            self.assertEqual(G(3), em.G_FLOOR)


class Brier(unittest.TestCase):
    def test_hand_computed(self):
        time, event = [1, 2, 3], [1, 0, 2]
        G, Gm = em.censoring_km(time, event)
        self.assertAlmostEqual(G(2), 0.5)
        bs = em.brier_cr(time, event, [0.8, 0.5, 0.3], 2.5, G, Gm)
        self.assertAlmostEqual(bs, (0.04 + 0.18) / 3)

    def test_no_censoring(self):
        time, event = np.array([1, 2, 3, 4]), np.array([1, 2, 1, 2])
        G, Gm = em.censoring_km(time, event)
        perfect = ((time <= 2.5) & (event == 1)).astype(float)
        self.assertAlmostEqual(em.brier_cr(time, event, perfect, 2.5, G, Gm), 0.0)
        self.assertAlmostEqual(em.brier_cr(time, event, np.full(4, 0.5), 2.5, G, Gm), 0.25)

    def test_skill(self):
        self.assertAlmostEqual(em.brier_skill(0.15, 0.2), 0.25)

    def test_still_brier_perfect_predictions(self):
        time, event = np.array([5, 10, 30, 40, 50]), np.array([1, 2, 0, 0, 0])
        G, Gm = em.censoring_km(time, event)
        self.assertAlmostEqual(em.brier_still(time, event, [0, 0, 1, 1, 1], 30, G, Gm), 0.0)


class Calibration(unittest.TestCase):
    def test_constant_prediction_and_citl(self):
        time, event = np.array([1, 2, 3, 4]), np.array([1, 2, 1, 1])
        table, citl = em.calibration_table(time, event, np.full(4, 0.5), 3)
        self.assertEqual(len(table), 1)
        self.assertAlmostEqual(citl, 0.0)  # AJ CIF1(3) = 0.5

    def test_unreliable_flag(self):
        rng = np.random.default_rng(0)
        table, _ = em.calibration_table(rng.uniform(1, 50, 100), rng.integers(0, 3, 100), rng.uniform(0, 1, 100), 30)
        self.assertTrue(table.unreliable.all())


class Days(unittest.TestCase):
    def test_conditional_quantiles(self):
        linear = np.minimum(np.arange(91) * 0.01, 0.6)
        low = np.arange(91) * 0.05 / 90
        out = em.conditional_quantile_days(np.vstack([linear, low]), em.GRID)
        np.testing.assert_array_equal(out[0], [15, 30, 45])
        self.assertTrue(np.isnan(out[1]).all())

    def test_days_errors(self):
        r = em.days_errors([10, 20, 30], [1, 1, 1], [12, 15, 30], lo=[8, 10, 25], hi=[14, 18, 35])
        self.assertAlmostEqual(r['mae'], 7 / 3)
        self.assertAlmostEqual(r['medae'], 2.0)
        self.assertAlmostEqual(r['mean_signed_error'], -1.0)
        self.assertAlmostEqual(r['coverage'], 2 / 3)

    def test_days_errors_filters_and_nan(self):
        r = em.days_errors([10, 20, 95, 5], [1, 1, 1, 2], [12, np.nan, 90, 4])
        self.assertEqual((r['n'], r['n_nan_dropped']), (1, 1))


class CITLChecks(unittest.TestCase):
    def test_cs_cox_citl_must_not_exceed_lookup(self):
        results = {
            'null': {'bss': {90: 0.0}},
            'B0b': {'citl_t90': 0.07, 'bss': {90: 0.12}, 'c_index': {'all': {'c_index': 0.58}}},
            'M1': {'citl_t90': 0.049, 'mean_p_adopt_90': 0.484, 'bss': {90: 0.16},
                   'c_index': {'all': {'c_index': 0.61}}},
        }
        check = next(c for c in step8_checks(results) if c['check'] == 'CS-Cox CITL@90 <= lookup CITL@90')
        self.assertTrue(check['ok'])

        results['M1']['citl_t90'] = 0.071
        check = next(c for c in step8_checks(results) if c['check'] == 'CS-Cox CITL@90 <= lookup CITL@90')
        self.assertFalse(check['ok'])


class CIndex(unittest.TestCase):
    def test_separates_ranked_risk(self):
        rng = np.random.default_rng(1)
        n = 400
        risk = rng.uniform(size=n)
        time = 80 * (1 - risk) + rng.uniform(1, 5, n)  # higher risk -> earlier adoption
        event = np.ones(n, dtype=int)
        self.assertGreater(em.c_index_adopt(time, event, risk, time, event, tau=90)['c_index'], 0.9)
        self.assertAlmostEqual(em.c_index_adopt(time, event, np.zeros(n), time, event, tau=90)['c_index'], 0.5)

    def test_all_true_mask_matches_none(self):
        rng = np.random.default_rng(15)
        n = 80
        time = rng.uniform(1, 80, n)
        event = rng.integers(0, 3, n)
        risk = rng.uniform(size=n)
        all_rows = em.c_index_adopt(time, event, risk, time, event, mask=None)
        masked = em.c_index_adopt(time, event, risk, time, event, mask=np.ones(n, dtype=bool))
        self.assertEqual(all_rows, masked)

    def test_mask_matches_explicit_subset_and_keeps_full_train(self):
        rng = np.random.default_rng(17)
        n = 100
        train_time = rng.uniform(1, 80, n)
        train_event = rng.integers(0, 3, n)
        time = rng.uniform(1, 80, n)
        event = rng.integers(0, 3, n)
        risk = rng.uniform(size=n)
        mask = np.arange(n) % 2 == 0
        got = em.c_index_adopt(time, event, risk, train_time, train_event, mask=mask)
        expected = em.c_index_adopt(time[mask], event[mask], risk[mask], train_time, train_event)
        self.assertEqual(got, expected)
        self.assertEqual(got['n_used'], int(mask.sum()))

    def test_all_risks_tied(self):
        rng = np.random.default_rng(19)
        n = 100
        time = rng.uniform(1, 80, n)
        event = rng.integers(0, 3, n)
        result = em.c_index_adopt(time, event, np.ones(n), time, event)
        self.assertAlmostEqual(result['c_index'], 0.5)
        self.assertAlmostEqual(result['tied_risk_share'], 1.0)

    def test_generic_ipcw_c_index_supports_any_exit(self):
        rng = np.random.default_rng(22)
        n = 250
        risk = rng.uniform(size=n)
        time = 60 * (1 - risk) + rng.uniform(0.1, 1, n)
        event = rng.integers(0, 2, n).astype(bool)
        result = em.c_index_ipcw(time, event, risk, time, event, tau=30)
        self.assertGreater(result['c_index'], 0.9)


if __name__ == '__main__':
    unittest.main(verbosity=2)
