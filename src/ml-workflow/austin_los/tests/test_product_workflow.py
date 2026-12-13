import json

from los_cox_workflow import run_product_v1


def test_workflow_exports_sample_instead_of_tiers(tmp_path, monkeypatch):
    steps = (
        'eda', 'check_window_support', 'check_early_exits', 'train_baselines',
        'run_eval', 'evaluate_product_outputs', 'run_landmark_eval', 'predict_sample',
    )
    called = []
    monkeypatch.setattr(run_product_v1, 'RESULTS_DIR', tmp_path)
    monkeypatch.setattr(run_product_v1, 'load_config', lambda _: {'seed': 42})
    monkeypatch.setattr(run_product_v1, '_run_metadata', lambda config: {'config': config})
    for name in steps:
        module = run_product_v1.baseline_eda if name == 'eda' else getattr(run_product_v1, name)

        def main(args, step=name):
            assert args == ['--config', 'custom.yaml']
            called.append(step)

        monkeypatch.setattr(module, 'main', main)

    run_product_v1.main(['--config', 'custom.yaml'])

    assert called == list(steps)
    log = json.loads((tmp_path / 'product_v1/run_log.json').read_text())
    assert [step['name'] for step in log['steps']] == list(steps)
    assert all(step['status'] == 'completed' for step in log['steps'])
