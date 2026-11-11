"""submit_vertex_job forwards --legacy-min-year only when given (otherwise the image's config value applies)."""
import pytest

from los_cox.scripts import submit_vertex_job as sv
from los_cox.scripts import train as train_script

BASE = ['--image', 'img:tag', '--model', 'lgbm', '--config', 'configs/lgbm.yaml', '--data-uri', 'gs://b/data/v1']


def _args(*extra):
    return sv.build_train_args(sv.parse_args([*BASE, *extra]), 'gs://b/models')


def test_omitted_flag_is_not_forwarded():
    args = _args('--run-name', 'r1')
    assert '--legacy-min-year' not in args
    assert args == ['--model', 'lgbm', '--config', 'configs/lgbm.yaml', '--data-uri', 'gs://b/data/v1',
                    '--output-uri', 'gs://b/models', '--run-name', 'r1']


@pytest.mark.parametrize('value', ['2020', 'null'])
def test_flag_is_forwarded_and_accepted_by_the_trainer(value):
    args = _args('--legacy-min-year', value)
    assert args[-2:] == ['--legacy-min-year', value]
    parsed = train_script.parse_args(args)          # the container entry point accepts exactly these args
    assert parsed.legacy_min_year == value


def test_invalid_year_is_rejected_before_submission():
    with pytest.raises(SystemExit):
        _args('--legacy-min-year', 'twenty')
