"""WANDB_EXTRA_TAGS is merged into the run tags (WANDB_TAGS is ignored by W&B once tags are passed explicitly)."""
from types import SimpleNamespace

import pytest

from los_cox import tracking


def test_run_tags_default_and_vertex():
    assert tracking.run_tags('cox_cs', ('alpha_on_val',), None, env={}) == ['austin_los', 'cox_cs', 'alpha_on_val', 'local']
    assert tracking.run_tags('lgbm', (), '123', env={})[-1] == 'vertex'


def test_extra_tags_from_env_are_merged_in_order_without_duplicates():
    env = {'WANDB_EXTRA_TAGS': ' pipeline , austin-79cc99fb,,lgbm '}
    assert tracking.run_tags('lgbm', ('hparams_on_val',), '1', env=env) == \
        ['austin_los', 'lgbm', 'hparams_on_val', 'vertex', 'pipeline', 'austin-79cc99fb']


def test_overlong_tag_is_rejected():
    with pytest.raises(ValueError, match='64'):
        tracking.run_tags('lgbm', env={'WANDB_EXTRA_TAGS': 'x' * 65})


def test_start_run_passes_merged_tags_to_wandb(monkeypatch):
    captured = {}
    monkeypatch.setenv('WANDB_EXTRA_TAGS', 'pipeline')
    monkeypatch.delenv('CLOUD_ML_JOB_ID', raising=False)
    monkeypatch.setattr(tracking, '_ensure_api_key', lambda: 'test')
    monkeypatch.setattr(tracking.wandb, 'init', lambda **kw: captured.update(kw) or SimpleNamespace(**kw))
    args = SimpleNamespace(model='cox_cs', seed=42, data_uri='d', eval_test=False, run_name='r')
    tracking.start_run(args, {}, enabled=True, extra_tags=('alpha_on_val',))
    assert captured['tags'] == ['austin_los', 'cox_cs', 'alpha_on_val', 'local', 'pipeline']
    assert captured['job_type'] == 'train' and captured['name'] == 'r'
