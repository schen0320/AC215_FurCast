"""Evaluate conditional shelter risks at configured landmarks on validation."""
import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eval_metrics as em
from src.data_io import load_split
from src.paths import FIGURES_DIR, RESULTS_DIR, load_config
from src.product_outputs import product_outputs


MODELS = ('population_average', 'lookup', 'cs_cox')


def landmark_subset(labels, d):
    """Keep episodes observed beyond d, reset the episode clock to the landmark."""
    keep = labels.time.to_numpy(dtype=float) > d
    shifted = labels.loc[keep].copy().reset_index(drop=True)
    shifted['time'] = shifted.time.astype(float) - d
    return keep, shifted


def _subgroup_assertions(raw, time, event, prediction_adopt, prediction_still, horizon, G, G_minus,
                         overall_adopt, overall_still):
    weighted_adopt = 0.0
    weighted_still = 0.0
    for group in sorted(raw.intake_type.astype(str).unique()):
        mask = raw.intake_type.astype(str).to_numpy() == group
        n = int(mask.sum())
        if not n:
            continue
        weighted_adopt += n * em.brier_cr(time[mask], event[mask], prediction_adopt[mask], horizon, G, G_minus)
        weighted_still += n * em.brier_still(time[mask], event[mask], prediction_still[mask], horizon, G, G_minus)
    if abs(weighted_adopt / len(time) - overall_adopt) > 1e-12:
        raise AssertionError('intake-type weighted adoption Brier does not equal overall Brier')
    if abs(weighted_still / len(time) - overall_still) > 1e-12:
        raise AssertionError('intake-type weighted still Brier does not equal overall Brier')


def cluster_bootstrap_cindex(time, event, risk, animal_id, train_time, train_event, tau,
                             n_boot=1000, seed=42):
    """Percentile CI for IPCW C-index from validation animal-cluster resampling."""
    time = np.asarray(time, dtype=float)
    event = np.asarray(event, dtype=bool)
    risk = np.asarray(risk, dtype=float)
    animal_id = np.asarray(animal_id).astype(str)
    clusters = np.unique(animal_id)
    rows_by_cluster = [np.flatnonzero(animal_id == animal) for animal in clusters]
    rng = np.random.default_rng(seed)
    scores = []
    for _ in range(n_boot):
        sampled = rng.integers(0, len(clusters), size=len(clusters))
        indices = np.concatenate([rows_by_cluster[index] for index in sampled])
        try:
            score = em.c_index_ipcw(time[indices], event[indices], risk[indices], train_time,
                                    train_event, tau=tau)['c_index']
        except ValueError:
            continue
        if np.isfinite(score):
            scores.append(score)
    if len(scores) < max(20, int(0.9 * n_boot)):
        raise ValueError(f'only {len(scores)} of {n_boot} C-index bootstrap replicates were valid')
    lower, upper = np.quantile(scores, [0.025, 0.975])
    return float(lower), float(upper)


def evaluate_landmark(train, validation, raw_validation, predictions, d, horizon,
                      n_boot=1000, seed=42):
    train_keep, train_landmark = landmark_subset(train, d)
    val_keep, val_landmark = landmark_subset(validation, d)
    raw = raw_validation.loc[val_keep].reset_index(drop=True)
    if train_landmark.empty or val_landmark.empty:
        raise ValueError(f'landmark {d} has an empty train or validation risk set')
    train_time = train_landmark.time.to_numpy(dtype=float)
    train_event = train_landmark.event_type.to_numpy(dtype=int)
    time = val_landmark.time.to_numpy(dtype=float)
    event = val_landmark.event_type.to_numpy(dtype=int)
    G, G_minus = em.censoring_km(time, event)
    g_horizon = float(G(horizon))
    rows = []
    brier_reference = None
    for model in MODELS:
        curves = predictions[model]
        output = product_outputs(curves['cif_adopt'][val_keep], curves['cif_other'][val_keep],
                                np.full(int(val_keep.sum()), d, dtype=int), h=horizon)
        p_adopt = output.p_adopt_next30.to_numpy(dtype=float)
        p_still = output.p_still_next30.to_numpy(dtype=float)
        brier_adopt = em.brier_cr(time, event, p_adopt, horizon, G, G_minus)
        brier_still = em.brier_still(time, event, p_still, horizon, G, G_minus)
        adoption_cindex = em.c_index_ipcw(time, event == 1, p_adopt, train_time,
                                          train_event == 1, tau=horizon)
        any_exit_cindex = em.c_index_ipcw(time, event != 0, 1.0 - p_still, train_time,
                                          train_event != 0, tau=horizon)
        animal_id = raw.animal_id.astype(str).to_numpy()
        adopt_ci = cluster_bootstrap_cindex(time, event == 1, p_adopt, animal_id,
                            train_time, train_event == 1, horizon,
                            n_boot=n_boot, seed=seed + d * 100 + MODELS.index(model))
        exit_ci = cluster_bootstrap_cindex(time, event != 0, 1.0 - p_still, animal_id,
                           train_time, train_event != 0, horizon,
                           n_boot=n_boot, seed=seed + d * 100 + MODELS.index(model) + 50)
        observed_adopt, observed_other, observed_still = em.aalen_johansen_cif(time, event, [horizon])
        citl_adopt = float(p_adopt.mean() - observed_adopt[0])
        citl_still = float(p_still.mean() - observed_still[0])
        if model == 'population_average':
            brier_reference = (brier_adopt, brier_still)
        _subgroup_assertions(raw, time, event, p_adopt, p_still, horizon, G, G_minus,
                             brier_adopt, brier_still)
        rows.append({
            'model': model,
            'landmark_day': d,
            'horizon_days': horizon,
            'n_train_at_risk': len(train_landmark),
            'n_validation': len(val_landmark),
            'n_adopt': int(((event == 1) & (time <= horizon)).sum()),
            'n_other': int(((event == 2) & (time <= horizon)).sum()),
            'n_still': int(((time > horizon) | ((event == 0) & (time == horizon))).sum()),
            'n_censored_before_horizon': int(((event == 0) & (time < horizon)).sum()),
            'G_30': g_horizon,
            'brier_adopt': brier_adopt,
            'brier_still': brier_still,
            'c_index_adopt': adoption_cindex['c_index'],
            'c_index_adopt_ci_lower': adopt_ci[0],
            'c_index_adopt_ci_upper': adopt_ci[1],
            'c_index_any_exit': any_exit_cindex['c_index'],
            'c_index_any_exit_ci_lower': exit_ci[0],
            'c_index_any_exit_ci_upper': exit_ci[1],
            'citl_adopt': citl_adopt,
            'citl_still': citl_still,
            'mean_p_adopt_next30': float(p_adopt.mean()),
            'mean_p_still_next30': float(p_still.mean()),
            'n_adopt_events_for_cindex': adoption_cindex['n_events'],
            'n_any_exit_events_for_cindex': any_exit_cindex['n_events'],
        })
    for row in rows:
        row['bss_adopt'] = em.brier_skill(row['brier_adopt'], brier_reference[0])
        row['bss_still'] = em.brier_skill(row['brier_still'], brier_reference[1])
        row['bss_mean'] = em.brier_skill((row['brier_adopt'] + row['brier_still']) / 2,
                                         sum(brier_reference) / 2)
    return rows


def _load_prediction_bundles(curve_dir, episode_ids):
    predictions = {}
    for model in MODELS:
        path = curve_dir / f'{model}_val.npz'
        with np.load(path, allow_pickle=False) as bundle:
            ids = bundle['episode_id'].astype(str)
            if not np.array_equal(ids, np.asarray(episode_ids, dtype=str)):
                raise ValueError(f'{path.name}: episode ids do not match validation labels')
            predictions[model] = {'cif_adopt': bundle['cif_adopt'], 'cif_other': bundle['cif_other']}
    return predictions


def plot_cindices(metrics, figure_path):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for axis, column, title in zip(axes, ('c_index_adopt', 'c_index_any_exit'),
                                   ('Adoption within 30 days', 'Any exit within 30 days')):
        for model in MODELS:
            values = metrics[metrics.model.eq(model)].sort_values('landmark_day')
            lower = values[f'{column}_ci_lower'].to_numpy()
            upper = values[f'{column}_ci_upper'].to_numpy()
            estimate = values[column].to_numpy()
            axis.errorbar(values.landmark_day, estimate,
                          yerr=np.vstack([estimate - lower, upper - estimate]),
                          marker='o', capsize=2, label=model.replace('_', ' '))
        axis.axhline(0.5, color='gray', linestyle='--', linewidth=1)
        axis.set_title(title)
        axis.set_xlabel('Landmark day')
        axis.set_ylim(0.35, 0.8)
        axis.grid(alpha=0.25)
    axes[0].set_ylabel('IPCW C-index')
    axes[1].legend(fontsize=8)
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
    n_boot = int(config['landmark_cindex_bootstrap_replicates'])
    seed = int(config['seed'])
    _, train, _ = load_split('train')
    _, validation, raw_validation = load_split('validation')
    curve_dir = RESULTS_DIR / 'product_v1' / 'curves'
    predictions = _load_prediction_bundles(curve_dir, validation.episode_id)
    landmarks = list(config['landmarks_primary']) + list(config['landmarks_report_only'])
    rows = []
    for d in landmarks:
        rows.extend(evaluate_landmark(train, validation, raw_validation, predictions, int(d), horizon,
                                      n_boot=n_boot, seed=seed))
    metrics = pd.DataFrame(rows)
    output_dir = RESULTS_DIR / 'product_v1'
    output_dir.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(output_dir / 'landmark_metrics.csv', index=False)
    plot_cindices(metrics, FIGURES_DIR / 'landmark_cindex.png')
    print(metrics.to_string(index=False))
    return metrics


if __name__ == '__main__':
    main()