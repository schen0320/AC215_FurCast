"""Evaluate landmark tier calibration and weekly retrospective shelter snapshots."""
import argparse
import json
import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eval_metrics as em
from src.data_io import load_split
from src.paths import CURRENT_ARRAYS_DIR, FIGURES_DIR, RESULTS_DIR, load_config
from src.product_outputs import assign_tier, product_outputs


MODELS = ('population_average', 'lookup', 'cs_cox')
TIER_NAMES = ('attention', 'moderate', 'soon')
SNAPSHOT_GROUPS = ('new', 'attention', 'moderate', 'soon', 'long_stay')
VALIDATION_CUTOFF = pd.Timestamp('2026-07-01T00:00:00-05:00').tz_convert('UTC')


def _weighted_aj(time, event, weights, horizon):
    times, inverse = np.unique(np.asarray(time, dtype=float), return_inverse=True)
    weights = np.asarray(weights, dtype=float)
    risk_at_time = np.cumsum(np.bincount(inverse, weights=weights)[::-1])[::-1]
    adopt = np.bincount(inverse, weights=weights * (np.asarray(event) == 1))
    other = np.bincount(inverse, weights=weights * (np.asarray(event) == 2))
    keep = (times <= horizon) & (risk_at_time > 0)
    at_risk = risk_at_time[keep]
    if not at_risk.size:
        return np.array([0.0, 0.0, 1.0])
    d_adopt, d_other = adopt[keep], other[keep]
    survival_factor = np.clip(1.0 - (d_adopt + d_other) / at_risk, 0.0, 1.0)
    survival_before = np.concatenate([[1.0], np.cumprod(survival_factor[:-1])])
    cif_adopt = np.sum(survival_before * d_adopt / at_risk)
    cif_other = np.sum(survival_before * d_other / at_risk)
    return np.array([cif_adopt, cif_other, np.prod(survival_factor)])


def cluster_bootstrap_aj(time, event, animal_id, horizon=30, n_boot=1000, seed=42):
    """AJ point estimate and percentile CI from an animal-cluster bootstrap."""
    time = np.asarray(time, dtype=float)
    event = np.asarray(event, dtype=int)
    clusters, cluster_codes = np.unique(np.asarray(animal_id).astype(str), return_inverse=True)
    if not len(time) or len(time) != len(event) or len(time) != len(cluster_codes):
        raise ValueError('time, event, and animal_id must be non-empty arrays of equal length')
    point = em.aalen_johansen_cif(time, event, [horizon])
    point = np.array([curve[0] for curve in point])
    rng = np.random.default_rng(seed)
    samples = np.empty((n_boot, 3), dtype=float)
    probabilities = np.full(len(clusters), 1.0 / len(clusters))
    for replicate in range(n_boot):
        cluster_weights = rng.multinomial(len(clusters), probabilities)
        row_weights = cluster_weights[cluster_codes]
        samples[replicate] = _weighted_aj(time, event, row_weights, horizon)
    lower, upper = np.quantile(samples, [0.025, 0.975], axis=0)
    return point, lower, upper


def _curve_bundles(curve_dir, episode_ids):
    curves = {}
    for model in MODELS:
        path = curve_dir / f'{model}_val.npz'
        with np.load(path, allow_pickle=False) as bundle:
            if not np.array_equal(bundle['episode_id'].astype(str), np.asarray(episode_ids, dtype=str)):
                raise ValueError(f'{path.name}: episode ids do not match validation label order')
            curves[model] = (bundle['cif_adopt'], bundle['cif_other'])
    return curves


def _tier_labels(p_still, d, d_min, d_max, quantiles):
    labels = np.full(len(d), 'new', dtype=object)
    labels[d > d_max] = 'long_stay'
    eligible = (d >= d_min) & (d <= d_max) & np.isfinite(p_still)
    labels[(d >= d_min) & (d <= d_max) & ~np.isfinite(p_still)] = 'no_prediction'
    labels[eligible] = assign_tier(p_still[eligible], d[eligible], quantiles, d_min, d_max)
    return labels


def evaluate_tier_calibration(labels, raw, curves, landmarks, horizon, d_min, d_max,
                              quantiles, n_boot, seed):
    rows = []
    for model_index, model in enumerate(MODELS):
        cif_adopt, cif_other = curves[model]
        for d_index, d in enumerate(landmarks):
            prediction_origin = 0 if d < d_min else d
            keep = labels.time.to_numpy(dtype=float) > prediction_origin
            shifted_labels = labels.loc[keep].reset_index(drop=True)
            shifted_labels['time'] = shifted_labels.time.astype(float) - prediction_origin
            shifted_raw = raw.loc[keep].reset_index(drop=True)
            outputs = product_outputs(cif_adopt[keep], cif_other[keep],
                                     np.full(int(keep.sum()), prediction_origin), h=horizon)
            tier = _tier_labels(outputs.p_still_next30.to_numpy(), np.full(int(keep.sum()), d),
                                d_min, d_max, quantiles)
            group_names = TIER_NAMES if d >= d_min else ('new',)
            group_actual = {}
            for group_index, group_name in enumerate(group_names):
                selected = tier == group_name
                if not selected.any():
                    continue
                time = shifted_labels.time.to_numpy(dtype=float)
                event = shifted_labels.event_type.to_numpy(dtype=int)
                animal_id = shifted_raw.animal_id.astype(str).to_numpy()
                point, lower, upper = cluster_bootstrap_aj(
                    time[selected], event[selected], animal_id[selected], horizon=horizon, n_boot=n_boot,
                    seed=seed + model_index * 10000 + d_index * 100 + group_index)
                group_actual[group_name] = point
                rows.append({
                    'model': model, 'landmark_day': d, 'prediction_origin_day': prediction_origin,
                    'tier': group_name, 'n_animals': int(selected.sum()),
                    'n_adopt_by_horizon': int(((event[selected] == 1) & (time[selected] <= horizon)).sum()),
                    'n_other_by_horizon': int(((event[selected] == 2) & (time[selected] <= horizon)).sum()),
                    'n_censored_before_horizon': int(((event[selected] == 0) & (time[selected] < horizon)).sum()),
                    'mean_pred_adopt': float(outputs.loc[selected, 'p_adopt_next30'].mean()),
                    'mean_pred_other': float(outputs.loc[selected, 'p_other_next30'].mean()),
                    'mean_pred_still': float(outputs.loc[selected, 'p_still_next30'].mean()),
                    'actual_cif_adopt': point[0], 'actual_cif_adopt_ci_lower': lower[0],
                    'actual_cif_adopt_ci_upper': upper[0], 'actual_cif_other': point[1],
                    'actual_cif_other_ci_lower': lower[1], 'actual_cif_other_ci_upper': upper[1],
                    'actual_still': point[2], 'actual_still_ci_lower': lower[2],
                    'actual_still_ci_upper': upper[2],
                })
            order_pass = (d < d_min or all(name in group_actual for name in TIER_NAMES)
                          and group_actual['attention'][2] > group_actual['moderate'][2] > group_actual['soon'][2])
            for row in rows:
                if row['model'] == model and row['landmark_day'] == d:
                    row['stay_order_pass'] = order_pass
    return pd.DataFrame(rows)


def active_snapshot_cohort(all_labels, snapshot):
    rows = all_labels.loc[all_labels.split.isin(['train', 'validation'])
                          & all_labels.split_exclusion_reason.fillna('').eq('')].copy()
    rows['intake_utc'] = pd.to_datetime(rows.prediction_time, utc=True)
    rows['exit_utc'] = pd.to_datetime(rows.outcome_time, utc=True, errors='coerce')
    snapshot_utc = pd.Timestamp(snapshot).tz_convert('UTC')
    active = rows.loc[(rows.intake_utc <= snapshot_utc)
                      & (rows.exit_utc.isna() | (rows.exit_utc > snapshot_utc))]
    active = active.sort_values('intake_utc').drop_duplicates('animal_id', keep='last').copy()
    active['days_in_shelter'] = np.floor((snapshot_utc - active.intake_utc).dt.total_seconds() / 86400).astype(int)
    return active.reset_index(drop=True)


def snapshot_outcomes(active, snapshot, horizon):
    snapshot_utc = pd.Timestamp(snapshot).tz_convert('UTC')
    horizon_end = snapshot_utc + pd.Timedelta(horizon, unit='D')
    times, events = [], []
    for row in active.itertuples():
        exit_time = row.exit_utc
        cause = row.event_cause_snapshot
        if pd.notna(exit_time) and exit_time <= horizon_end:
            times.append(max((exit_time - snapshot_utc).total_seconds() / 86400, 1e-6))
            events.append(1 if cause == 'adoption' else 2)
        else:
            times.append(float(horizon))
            events.append(0)
    return np.asarray(times), np.asarray(events, dtype=int)


def _all_episode_model_inputs():
    train_X, train_labels, train_raw = load_split('train')
    val_X, val_labels, val_raw = load_split('validation')
    episode_ids = np.concatenate([train_labels.episode_id.to_numpy(), val_labels.episode_id.to_numpy()])
    X = np.vstack([train_X, val_X])
    raw = pd.concat([train_raw, val_raw], ignore_index=True)
    if pd.Series(episode_ids).duplicated().any():
        raise ValueError('episode_id must be unique across train and validation')
    return train_labels, episode_ids, X, raw


def snapshot_model_curves(episode_ids, X, raw, requested_ids, train_labels, models_dir):
    positions = pd.Series(np.arange(len(episode_ids)), index=episode_ids)
    indices = positions.loc[requested_ids].to_numpy(dtype=int)
    raw_indexed = raw.set_index('episode_id', drop=False)
    selected_raw = raw_indexed.loc[requested_ids].reset_index(drop=True)
    selected_X = X[indices]
    pop = em.aalen_johansen_cif(train_labels.time, train_labels.event_type, np.arange(91))
    population_curves = (np.tile(pop[0], (len(indices), 1)), np.tile(pop[1], (len(indices), 1)))
    lookup = joblib.load(models_dir / 'B0b.joblib')
    lookup_curves, _ = lookup.predict_curves_with_usage(selected_raw)
    cox = joblib.load(models_dir / 'M1.joblib')
    cox_curves = cox.predict_curves(selected_X)
    return {'population_average': population_curves, 'lookup': lookup_curves[:2], 'cs_cox': cox_curves[:2]}


def evaluate_snapshots(all_labels, episode_ids, X, raw, train_labels, models_dir, dates,
                       horizon, d_min, d_max, quantiles, n_boot, seed):
    rows = []
    raw_index = raw.set_index('episode_id', drop=False)
    cutoff = VALIDATION_CUTOFF
    for snapshot_index, snapshot in enumerate(dates):
        snapshot_utc = pd.Timestamp(snapshot).tz_convert('UTC')
        horizon_delta = pd.Timedelta(horizon, unit='D')
        if snapshot_utc + horizon_delta > cutoff:
            raise ValueError(f'{snapshot}: decision window extends past validation cutoff')
        active = active_snapshot_cohort(all_labels, snapshot)
        if active.empty:
            continue
        requested_ids = active.episode_id.to_numpy()
        raw_active = raw_index.loc[requested_ids].reset_index(drop=True)
        days = active.days_in_shelter.to_numpy(dtype=int)
        actual_time, actual_event = snapshot_outcomes(active, snapshot, horizon)
        long_stay_share = float((days > d_max).mean())
        model_curves = snapshot_model_curves(episode_ids, X, raw, requested_ids, train_labels, models_dir)
        for model_index, model in enumerate(MODELS):
            cif_adopt, cif_other = model_curves[model]
            predicted_adopt = np.full(len(active), np.nan)
            predicted_other = np.full(len(active), np.nan)
            predicted_still = np.full(len(active), np.nan)
            predictable = days <= d_max
            prediction_day = np.where(days[predictable] < d_min, 0, days[predictable])
            outputs = product_outputs(cif_adopt[predictable], cif_other[predictable], prediction_day, h=horizon)
            predicted_adopt[predictable] = outputs.p_adopt_next30.to_numpy()
            predicted_other[predictable] = outputs.p_other_next30.to_numpy()
            predicted_still[predictable] = outputs.p_still_next30.to_numpy()
            tiers = _tier_labels(predicted_still, days, d_min, d_max, quantiles)
            for group_index, group_name in enumerate(SNAPSHOT_GROUPS):
                selected = tiers == group_name
                if not selected.any():
                    continue
                point, lower, upper = cluster_bootstrap_aj(
                    actual_time[selected], actual_event[selected], active.animal_id.astype(str).to_numpy()[selected],
                    horizon=horizon, n_boot=n_boot,
                    seed=seed + snapshot_index * 100000 + model_index * 1000 + group_index)
                event_time = actual_time[selected]
                event_type = actual_event[selected]
                rows.append({
                    'snapshot_date': pd.Timestamp(snapshot).date().isoformat(), 'model': model, 'group': group_name,
                    'n_animals': int(selected.sum()), 'snapshot_n': len(active),
                    'long_stay_n': int((days > d_max).sum()), 'long_stay_share': long_stay_share,
                    'n_adopt_by_horizon': int(((event_type == 1) & (event_time <= horizon)).sum()),
                    'n_other_by_horizon': int(((event_type == 2) & (event_time <= horizon)).sum()),
                    'mean_pred_adopt': float(np.nanmean(predicted_adopt[selected])) if group_name != 'long_stay' else np.nan,
                    'mean_pred_other': float(np.nanmean(predicted_other[selected])) if group_name != 'long_stay' else np.nan,
                    'mean_pred_still': float(np.nanmean(predicted_still[selected])) if group_name != 'long_stay' else np.nan,
                    'actual_cif_adopt': point[0], 'actual_cif_adopt_ci_lower': lower[0],
                    'actual_cif_adopt_ci_upper': upper[0], 'actual_cif_other': point[1],
                    'actual_cif_other_ci_lower': lower[1], 'actual_cif_other_ci_upper': upper[1],
                    'actual_still': point[2], 'actual_still_ci_lower': lower[2],
                    'actual_still_ci_upper': upper[2],
                })
    return pd.DataFrame(rows)


def plot_tier_calibration(calibration, figure_path):
    model = 'cs_cox'
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=True)
    for axis, day in zip(axes, (7, 14, 30)):
        data = calibration.loc[calibration.model.eq(model) & calibration.landmark_day.eq(day)]
        ordered = [name for name in ('new', *TIER_NAMES) if name in set(data.tier)]
        data = data.set_index('tier').reindex(ordered).dropna(subset=['actual_still'])
        positions = np.arange(len(data))
        actual = data.actual_still.to_numpy()
        errors = np.vstack([actual - data.actual_still_ci_lower.to_numpy(),
                            data.actual_still_ci_upper.to_numpy() - actual])
        axis.errorbar(positions, actual, yerr=errors, marker='o', capsize=3, label='AJ observed')
        axis.plot(positions, data.mean_pred_still, marker='s', linestyle='--', label='Mean prediction')
        axis.set_xticks(positions, data.index, rotation=20)
        axis.set_title(f'day {day}')
        axis.set_ylim(0, 1)
        axis.grid(alpha=0.25)
    axes[0].set_ylabel('Still in shelter at +30 days')
    axes[-1].legend(fontsize=8)
    fig.tight_layout()
    figure_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(figure_path, dpi=150)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    horizon = int(config['decision_horizon_h'])
    n_boot = int(config['snapshot_bootstrap_replicates'])
    seed = int(config['seed'])
    decisions_path = RESULTS_DIR / 'product_v1' / 'decisions.json'
    decisions = json.loads(decisions_path.read_text())
    d_min, d_max = decisions['dashboard_min_days'], decisions['dashboard_max_days']
    _, validation, raw_validation = load_split('validation')
    curves = _curve_bundles(RESULTS_DIR / 'product_v1' / 'curves', validation.episode_id)
    calibration = evaluate_tier_calibration(
        validation, raw_validation, curves, config['tier_calibration_landmarks'], horizon,
        d_min, d_max, config['tier_quantiles'], n_boot, seed)
    output_dir = RESULTS_DIR / 'product_v1'
    output_dir.mkdir(parents=True, exist_ok=True)
    calibration.to_csv(output_dir / 'tier_calibration.csv', index=False)
    plot_tier_calibration(calibration, FIGURES_DIR / 'tier_calibration.png')

    all_labels = pd.read_csv(CURRENT_ARRAYS_DIR / 'labels_and_splits.csv')
    train_labels, episode_ids, X, raw = _all_episode_model_inputs()
    dates = pd.date_range(config['snapshot_start'], config['snapshot_end'], freq='W-MON',
                          tz='America/Chicago')
    snapshots = evaluate_snapshots(
        all_labels, episode_ids, X, raw, train_labels, output_dir / 'models', dates,
        horizon, d_min, d_max, config['tier_quantiles'], n_boot, seed)
    snapshots.to_csv(output_dir / 'snapshot_tiers.csv', index=False)
    print('Tier calibration:')
    print(calibration.to_string(index=False))
    print('Snapshot long-stay share by date:')
    print(snapshots.loc[snapshots.model.eq('cs_cox')].groupby('snapshot_date')
          [['snapshot_n', 'long_stay_n', 'long_stay_share']].first().to_string())
    print(f'Wrote tier_calibration.csv, snapshot_tiers.csv and {FIGURES_DIR / "tier_calibration.png"}')
    return calibration, snapshots


if __name__ == '__main__':
    main()