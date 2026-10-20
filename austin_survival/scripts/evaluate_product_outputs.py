"""Evaluate shelter-facing conditional risks on validation complete-follow-up cohorts."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data_io import load_split
from src.paths import RESULTS_DIR, load_config
from src.product_outputs import assign_tier, product_outputs

MODELS = ('population_average', 'lookup', 'cs_cox')

def landmark_targets(labels, landmark, horizon):
    """Return at-risk, fully observed rows and their mutually exclusive next-window outcome."""
    time = labels.time.to_numpy(dtype=float)
    event = labels.event_type.to_numpy(dtype=int)
    at_risk = ((event == 0) & (time >= landmark)) | ((event != 0) & (time > landmark))
    complete = ((event != 0) & (time <= landmark + horizon)) | (time >= landmark + horizon)
    keep = at_risk & complete
    outcome = np.full(len(labels), -1, dtype=int)
    within = (event != 0) & (time > landmark) & (time <= landmark + horizon)
    outcome[keep & within & (event == 1)] = 0
    outcome[keep & within & (event == 2)] = 1
    outcome[keep & ~within] = 2
    return keep & (outcome >= 0), outcome


def landmark_status(labels, landmark):
    time = labels.time.to_numpy(dtype=float)
    event = labels.event_type.to_numpy(dtype=int)
    status = np.full(len(labels), 'at_risk', dtype=object)
    status[(event != 0) & (time <= landmark)] = 'not_at_risk'
    status[(event == 0) & (time < landmark)] = 'not_observed'
    return status


def score_landmark(labels, outputs, landmark, horizon):
    keep, outcome = landmark_targets(labels, landmark, horizon)
    probabilities = outputs[['p_adopt_next30', 'p_other_next30', 'p_still_next30']].to_numpy(dtype=float)
    keep &= np.isfinite(probabilities).all(axis=1)
    one_hot = np.eye(3)[outcome[keep]]
    losses = (probabilities[keep] - one_hot) ** 2
    return {'n': int(keep.sum()), 'brier_adopt': float(losses[:, 0].mean()),
            'brier_other': float(losses[:, 1].mean()), 'brier_still': float(losses[:, 2].mean()),
            'brier_multiclass': float(losses.sum(axis=1).mean())}


def load_curves(curve_dir, model, episode_ids):
    path = curve_dir / f'{model}_val.npz'
    with np.load(path, allow_pickle=False) as bundle:
        ids = bundle['episode_id'].astype(str)
        if not np.array_equal(ids, np.asarray(episode_ids, dtype=str)):
            raise ValueError(f'{path.name}: episode ids must match validation label order')
        if not np.array_equal(bundle['grid'], np.arange(91)):
            raise ValueError(f'{path.name}: expected daily grid 0..90')
        adopt, other = bundle['cif_adopt'], bundle['cif_other']
    return adopt, other


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    horizon = int(config['decision_horizon_h'])
    grid_max = int(config['curve_grid_max'])
    if grid_max != 90:
        raise ValueError('product_v1 curve grid is fixed at 0..90 days')
    _, labels, _ = load_split('validation')
    curve_dir = RESULTS_DIR / 'product_v1' / 'curves'
    output_dir = RESULTS_DIR / 'product_v1'
    output_dir.mkdir(parents=True, exist_ok=True)
    decisions_path = output_dir / 'decisions.json'
    decisions = json.loads(decisions_path.read_text()) if decisions_path.exists() else {}
    d_min = decisions.get('dashboard_min_days', config['dashboard_min_days'])
    d_max = decisions.get('dashboard_max_days', config['dashboard_max_days'])
    landmarks = list(config['landmarks_primary']) + list(config['landmarks_report_only'])
    prediction_rows, metric_rows = [], []
    for model in MODELS:
        adopt, other = load_curves(curve_dir, model, labels.episode_id)
        if adopt.shape != (len(labels), grid_max + 1) or other.shape != adopt.shape:
            raise ValueError(f'{model}: curves do not match configured grid and validation rows')
        for landmark in landmarks:
            prediction_origin = 0 if landmark < d_min else landmark
            outputs = product_outputs(adopt, other, prediction_origin, h=horizon, grid_max=grid_max)
            status = landmark_status(labels, landmark)
            if landmark in config['landmarks_report_only']:
                outputs['tier'] = np.where(status == 'at_risk', 'report_only', status)
            else:
                outputs['tier'] = status
                at_risk = status == 'at_risk'
                outputs.loc[at_risk, 'tier'] = assign_tier(
                    outputs.loc[at_risk, 'p_still_next30'].to_numpy(), np.full(at_risk.sum(), landmark),
                    config['tier_quantiles'], d_min, d_max)
            outputs.insert(0, 'episode_id', labels.episode_id.to_numpy())
            outputs.insert(0, 'model', model)
            outputs.insert(1, 'landmark_day', landmark)
            prediction_rows.append(outputs)
            metric_rows.append({'model': model, 'landmark_day': landmark, 'prediction_origin_day': prediction_origin,
                                'horizon_days': horizon,
                                'report_only': landmark in config['landmarks_report_only'],
                                'n_at_risk': int((status == 'at_risk').sum()),
                                **score_landmark(labels, outputs, prediction_origin, horizon)})
    predictions = pd.concat(prediction_rows, ignore_index=True)
    metrics = pd.DataFrame(metric_rows)
    predictions.to_csv(output_dir / 'validation_landmark_outputs.csv', index=False)
    metrics.to_csv(output_dir / 'validation_landmark_metrics.csv', index=False)
    print(metrics.to_string(index=False))
    print(f'Wrote validation outputs and metrics under {output_dir}')
    return metrics


if __name__ == '__main__':
    main()