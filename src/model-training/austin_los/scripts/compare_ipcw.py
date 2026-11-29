"""Run a matched baseline/IPCW experiment on train + validation only.

No test flag, deployment, promotion, or data writes. Both candidates use the same materialized
data, seed, legacy filter and hyperparameters. Only censoring_weighting differs.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
import yaml

from los_cox.artifacts import load_artifact
from los_cox.data import load_splits, materialize_data
from los_cox.evaluate import p_adopt_within
from los_cox.scripts import train as train_script


def compare_metrics(baseline, candidate, landmarks=(0, 30), horizon=30):
    """Pre-specified primary outcome: mean IPCW Brier at d=0 and d=30 (lower is better)."""
    keys = [f'd{d}/{metric}_{horizon}d' for d in landmarks
            for metric in ('brier_adopt', 'bss_adopt', 'auc_adopt', 'citl_adopt')]
    rows = []
    for key in keys:
        a, b = baseline.get(key), candidate.get(key)
        rows.append({'metric': key, 'baseline': a, 'ipcw': b,
                     'delta_ipcw_minus_baseline': b - a if a is not None and b is not None else None})
    primary_keys = [f'd{d}/brier_adopt_{horizon}d' for d in landmarks]
    primary = {'name': 'mean IPCW Brier over the pre-specified landmarks',
               'keys': primary_keys, 'direction': 'lower is better'}
    for name, metrics in [('baseline', baseline), ('ipcw', candidate)]:
        values = [metrics.get(k) for k in primary_keys]
        primary[name] = float(np.mean(values)) if all(v is not None for v in values) else None
    if primary['baseline'] is not None and primary['ipcw'] is not None:
        primary['delta_ipcw_minus_baseline'] = primary['ipcw'] - primary['baseline']
    return {'primary': primary, 'metrics': rows,
            'interpretation': 'Validation is also used for early stopping. These are model-selection results, '
                              'not held-out test results or evidence of statistical significance. '
                              'No model is automatically selected or deployed.'}


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-uri', required=True)
    parser.add_argument('--output-dir', required=True, help='new local directory; existing paths are rejected')
    parser.add_argument('--config', default=str(Path(__file__).parents[1] / 'configs/lgbm.yaml'))
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--wandb', action='store_true', help='opt in to W&B tracking with existing credentials')
    args = parser.parse_args(argv)
    output = Path(args.output_dir).expanduser().resolve()
    if output.exists():
        raise FileExistsError(f'Use a fresh output directory: {output}')
    if str(args.output_dir).startswith('gs://'):
        raise ValueError('--output-dir must be local; this experiment does not publish models')
    config = train_script.load_cfg(args.config)
    if config.get('model') != 'lgbm':
        raise ValueError('comparison requires a LightGBM config')
    config.setdefault('params', {})['censoring_weighting'] = 'none'
    evaluation = {**train_script.EVAL_DEFAULTS, **config.get('eval', {})}
    landmarks = tuple(evaluation['landmarks'])
    horizon = int(evaluation['horizon_days'])
    if landmarks != (0, 30) or horizon != 30:
        raise ValueError('this comparison pre-specifies d=0,30 and horizon=30; use the original evaluation config')
    # materialize_data excludes test labels and matrices; both runs reuse this same download.
    data_dir = materialize_data(args.data_uri, include_test=False)
    data_id, manifest, fingerprints = train_script.data_identity(data_dir, include_test=False)
    _, val, test = load_splits(data_dir, include_test=False)
    assert test is None
    output.mkdir(parents=True)
    plan = {'data_uri': args.data_uri, 'data_md5': data_id, 'data_files_md5': fingerprints,
            'data_version': (manifest or {}).get('data_version', 'unversioned'),
            'seed': args.seed, 'test_loaded': False, 'landmarks': list(landmarks), 'horizon_days': horizon,
            'primary_metric': 'mean(d0/brier_adopt_30d, d30/brier_adopt_30d)',
            'baseline_config': config, 'candidate_change': {'censoring_weighting': 'ipcw'}}
    (output / 'experiment_plan.json').write_text(json.dumps(plan, indent=2) + '\n')
    paths, scores = {}, {}
    for name, weighting in [('baseline', 'none'), ('ipcw', 'ipcw')]:
        cfg = deepcopy(config)
        cfg.setdefault('params', {})['censoring_weighting'] = weighting
        config_path = output / f'{name}.yaml'
        config_path.write_text(yaml.safe_dump(cfg, sort_keys=False))
        command = ['--model', 'lgbm', '--config', str(config_path), '--data-uri', str(data_dir),
                   '--output-uri', str(output / name), '--seed', str(args.seed),
                   '--run-name', f'ms4-austin-{name}-seed{args.seed}']
        if not args.wandb:
            command.append('--no-wandb')
        model_dir = Path(train_script.run(command))
        paths[name] = str(model_dir)
        scores[name] = json.loads((model_dir / 'metrics.json').read_text())['val']
        # Load the serialized output and exercise the public prediction interface on validation.
        model = load_artifact(model_dir / 'model.joblib')
        for d in landmarks:
            prediction = p_adopt_within(model, val, d, horizon)
            if prediction.shape != (len(val),) or not np.isfinite(prediction).all():
                raise ValueError(f'{name}: invalid predictions after model reload')
            if np.any((prediction < 0) | (prediction > 1)):
                raise ValueError(f'{name}: probabilities outside [0,1]')
    if train_script.data_identity(data_dir, include_test=False)[2] != fingerprints:
        raise ValueError('Input files changed during the matched experiment')
    report = {**plan, **compare_metrics(scores['baseline'], scores['ipcw'], landmarks, horizon),
              'model_directories': paths, 'serialized_prediction_check': 'passed',
              'status': 'validation_comparison_complete_no_promotion'}
    (output / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')
    lines = ['# Austin MS4 validation comparison', '',
             'Train/validation only. The held-out test was not loaded. No deployment or promotion.', '',
             '| Metric | Baseline | IPCW | IPCW minus baseline |', '|---|---:|---:|---:|']
    for row in report['metrics']:
        values = ['N/A' if row[k] is None else f'{row[k]:.6f}'
                  for k in ('baseline', 'ipcw', 'delta_ipcw_minus_baseline')]
        lines.append('| ' + ' | '.join([row['metric'], *values]) + ' |')
    lines.extend(['', report['interpretation'], '',
                  'Review calibration tables, IPCW effective sample sizes/floor flags, and subgroup '
                  'performance before selecting a model. Existing legacy identity and administrative '
                  'censoring limitations still apply.', ''])
    (output / 'comparison.md').write_text('\n'.join(lines))
    print(json.dumps(report['primary'], indent=2))
    print(f'Comparison saved to {output}')
    return report


def main():
    run()


if __name__ == '__main__':
    main()
