"""Decision gates use validation only, with no real model or dataset access."""
from copy import deepcopy
import unittest

from los_cox.scripts.train_recent_cox import choose_candidate


def evaluation(exceed, c_index=.6, bounds=0):
    return {'metrics': {f'd{d}': {'finite_median': {'exceed_rate': rate},
             'c_index_any_exit_ranked_median': {'c_index': c_index}, 'n_at_risk': 100,
             'n_lower_bound': bounds, 'n_invalid': 0} for d, rate in zip((0, 30), exceed)}}


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.old = evaluation((.35, .58))
        self.new = evaluation((.45, .52))

    def test_balanced_practical_win_can_select_candidate(self):
        self.assertEqual(choose_candidate(self.old, self.new, 231)['selected'], 'recent_full_refit')

    def test_improved_calibration_does_not_hide_ranking_decline(self):
        self.new['metrics']['d30']['c_index_any_exit_ranked_median']['c_index'] = .59
        self.assertEqual(choose_candidate(self.old, self.new, 231)['selected'], 'served_jdimt3hz')

    def test_one_landmark_improvement_is_insufficient(self):
        self.new['metrics']['d0']['finite_median']['exceed_rate'] = .34
        self.assertEqual(choose_candidate(self.old, self.new, 231)['selected'], 'served_jdimt3hz')

    def test_more_bounds_or_thin_tail_prevents_promotion(self):
        self.assertEqual(choose_candidate(self.old, self.new, 3)['selected'], 'served_jdimt3hz')
        self.new['metrics']['d0']['n_lower_bound'] = 1
        self.assertEqual(choose_candidate(self.old, self.new, 231)['selected'], 'served_jdimt3hz')

    def test_undefined_metric_fails_without_mutating_input(self):
        self.new['metrics']['d0']['finite_median']['exceed_rate'] = None
        before = deepcopy(self.new)
        self.assertEqual(choose_candidate(self.old, self.new, 231)['selected'], 'served_jdimt3hz')
        self.assertEqual(before, self.new)


if __name__ == '__main__':
    unittest.main()
