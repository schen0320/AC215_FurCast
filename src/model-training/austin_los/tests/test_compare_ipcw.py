"""The matched experiment must run real estimators without consuming test data."""
import json
from pathlib import Path

import pytest
import yaml

from los_cox.scripts import compare_ipcw
from los_cox.tests.test_train_smoke import synthetic_data_dir, no_network, _opened


def test_matched_experiment_offline(synthetic_data_dir, tmp_path, no_network):
    config = yaml.safe_load((Path(compare_ipcw.__file__).parents[1] / 'configs/lgbm.yaml').read_text())
    config['params']['lgbm'].update(n_estimators=20, num_leaves=5, min_child_samples=5, n_jobs=1)
    config['params']['early_stopping_rounds'] = 5
    cfg = tmp_path / 'smoke.yaml'
    cfg.write_text(yaml.safe_dump(config))
    output = tmp_path / 'comparison'
    start = len(_opened)
    report = compare_ipcw.run(['--data-uri', str(synthetic_data_dir), '--output-dir', str(output),
                               '--config', str(cfg)])
    accessed = {Path(p).name for p in _opened[start:]}
    assert not {'X_test.npz', 'labels_test.csv', 'labels_and_splits.csv'} & accessed
    assert not report['test_loaded']
    assert report['serialized_prediction_check'] == 'passed'
    assert report['status'] == 'validation_comparison_complete_no_promotion'
    assert len(report['metrics']) == 8
    assert (output / 'comparison.md').exists()
    assert json.loads((output / 'comparison.json').read_text())['data_md5'] == report['data_md5']
    for name in ('baseline', 'ipcw'):
        saved = Path(report['model_directories'][name])
        assert (saved / 'preprocessor.joblib').exists()
        assert (saved / 'val_landmark_calibration_d0_30d.csv').exists()
        assert (saved / 'val_landmark_calibration_d30_30d.csv').exists()
        assert not (saved / 'test_landmark_calibration_d0_30d.csv').exists()


def test_refuses_to_overwrite_existing_output(tmp_path):
    with pytest.raises(FileExistsError):
        compare_ipcw.run(['--data-uri', 'unused', '--output-dir', str(tmp_path)])


def test_test_scoring_cannot_be_enabled(tmp_path):
    with pytest.raises(SystemExit):
        compare_ipcw.run(['--data-uri', 'unused', '--output-dir', str(tmp_path / 'new'), '--eval-test'])


def test_missing_metric_is_unknown_not_zero():
    report = compare_ipcw.compare_metrics({'d0/brier_adopt_30d': .2}, {'d0/brier_adopt_30d': .1})
    assert report['primary']['baseline'] is None
    assert report['primary']['ipcw'] is None
    assert report['metrics'][0]['delta_ipcw_minus_baseline'] == pytest.approx(-.1)
    assert report['metrics'][1]['delta_ipcw_minus_baseline'] is None
