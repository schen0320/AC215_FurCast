"""Business holds may complete CI; crashes and malformed approvals must fail."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ci_report import decision
from los_cox_data.ms5_data import promotion_window


@pytest.mark.parametrize('status', ['blocked', 'rejected'])
def test_expected_hold_never_deploys(status):
    assert decision({'status': status}, 2) is False


@pytest.mark.parametrize('status,code', [('failed', 1), ('blocked', 1), ('eligible', 2),
                                        ('archive_failed', 0), ('rejected', 0)])
def test_errors_are_not_hidden(status, code):
    with pytest.raises(RuntimeError):
        decision({'status': status}, code)


def test_eligible_needs_real_promotion_and_gate():
    report = {'status': 'eligible', 'simulated': False, 'evaluation_purpose': 'promotion',
              'gate': {'policy_passed': True, 'eligible_for_deployment': True}}
    assert decision(report, 0)
    for change in ({'simulated': True}, {'evaluation_purpose': 'historical-replay'}, {'gate': {}}):
        with pytest.raises(RuntimeError):
            decision({**report, **change}, 0)


def test_maturity_changes_by_cohort_not_every_day():
    policy = {'followup_days': 90}
    def batch(date):
        return promotion_window(date + 'T00:00:00-06:00', policy)[1].strftime('%Y-%m')
    assert batch('2027-03-01') == batch('2027-03-02') == '2026-11'
    assert batch('2027-04-01') == '2026-12'
