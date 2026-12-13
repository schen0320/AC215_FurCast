"""Validate the remaining-stay quantity the Cloud Run API serves: the median remaining stay until any exit.

The API (src/deploy/cloud-run/austin/server.py) calls los_cox_deploy.scripts.predict_sample.predict_animals,
which transforms raw intake features with the fitted preprocessor, takes the model's curves on the 0..90 day grid
and converts them with los_cox_deploy.product_outputs.prediction_outputs (median of the conditional any-exit
survival; beyond the grid it returns only a lower bound of 90 - days_in_shelter). This script calls those same
functions; nothing about the served quantity is re-implemented here.

Models:  cox_cs from W&B run jdimt3hz (numerically identical to the served MS2 M1; --check-served-m1 asserts
         this on every validation animal) and km_baseline from W&B run y8eveyni (same curve for every animal).
Data:    frozen validation split of current_competing/v1. The test split is never downloaded or loaded.

Metrics per landmark d (animals still in care at d, as in evaluate.py):
  median_exceed_rate_d{d}: IPCW estimate of P(true remaining stay > predicted median) among animals whose median
      is inside the window. A calibrated median gives 0.5. The censoring KM is fitted on the landmark subset,
      exactly as evaluate._landmark_metrics does.
  lower_bound_exceed_rate_d{d}: the same for animals that only get a lower bound (should be >= 0.5).
  c_index_d{d}: Uno's IPCW concordance (em.c_index_ipcw, as in evaluate.py) between the predicted median and the
      observed remaining any-exit stay, truncated at the API window tau = 90 - d. Animals with only a lower bound
      are ranked at that bound (the longest possible prediction). Censoring is estimated from the train landmark
      subset. km_baseline predicts one median for everyone, so its C is 0.5 by construction (not computed).
  Decile calibration: predicted median vs the Kaplan-Meier median of the observed remaining stay per decile.

Usage (from src/model-training/austin_los):
  uv run python scripts/eval_served_median.py [--no-wandb] [--check-served-m1]
"""
import argparse
import json
import os
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from los_cox import eval_metrics as em  # noqa: E402
from los_cox import io_utils, tracking  # noqa: E402
from los_cox.artifacts import load_artifact  # noqa: E402
from los_cox.data import load_splits, materialize_data  # noqa: E402
from los_cox.scripts.run_landmark_eval import landmark_subset  # noqa: E402
from los_cox_deploy.prediction_schema import PredictionInput  # noqa: E402
from los_cox_deploy.product_outputs import prediction_outputs  # noqa: E402
from los_cox_deploy.scripts.predict_sample import DISPLAY_FEATURES, load_validation_features, predict_animals  # noqa: E402

REPO = Path(__file__).resolve().parents[4]
DATA_URI = 'gs://ac215-furcast/processed/austin_los/current_competing/v1'
MODELS = {'cox_cs': 'gs://ac215-furcast/models/austin_los/cox_cs/jdimt3hz',
          'km_baseline': 'gs://ac215-furcast/models/austin_los/km_baseline/y8eveyni'}
RUN_IDS = {'cox_cs': 'jdimt3hz', 'km_baseline': 'y8eveyni'}
# Served M1: results/austin_los/product_v1.dvc -> models/M1.joblib in the austin_los DVC remote.
SERVED_M1_URI = 'gs://ac215-furcast/austin-los/files/md5/5c/71ef5040d0dd1df40ffc5512ba2822'
GRID_MAX = 90       # the served curve grid (eval_metrics.H); prediction_outputs fixes grid_max=90
LANDMARKS = (0, 30)
OUT_DIR = REPO / 'docs/evidence/ms3/austin_pipeline/served_median'


def served_records(features, d):
    """API request bodies for the given validation rows at days_in_shelter = d (same fields as predict_sample)."""
    sample = features.loc[:, ['episode_id', *DISPLAY_FEATURES]].copy()
    sample['days_in_shelter'] = d
    records = sample.astype(object).where(sample.notna(), None).to_dict('records')
    return [PredictionInput.model_validate(record) for record in records]


def unpack(predictions):
    """(median or NaN, lower bound or NaN) per animal, from the API's RemainingStay objects."""
    median = np.array([np.nan if p.remaining_stay.estimated_days is None else p.remaining_stay.estimated_days
                       for p in predictions], dtype=float)
    bound = np.array([np.nan if p.remaining_stay.lower_bound_days is None else p.remaining_stay.lower_bound_days
                      for p in predictions], dtype=float)
    return median, bound


def ipcw_exceed_rate(time, event, threshold, mask, G):
    """IPCW estimate of P(R > threshold) over `mask`: mean of 1{R > m} / G(m). Censored before m -> weight 0."""
    if not mask.any():
        return float('nan')
    r, m = time[mask], threshold[mask]
    return float(np.mean((r > m) / G(m)))


def km_median(time, event, horizon=365):
    """First day the Kaplan-Meier any-exit survival is <= 0.5, or NaN if it stays above 0.5 during follow-up."""
    grid = np.arange(horizon + 1)
    surv = em.aalen_johansen_cif(time, event, grid)[2]
    crossed = np.flatnonzero(surv <= 0.5)
    observed_to = float(np.max(time)) if len(time) else 0.0
    if crossed.size and grid[crossed[0]] <= observed_to:
        return float(grid[crossed[0]])
    return float('nan')


def decile_table(pred, time, event, n_bins=10):
    """Deciles (by rank, so tied integer medians still split) of the predicted median vs KM median.

    A constant prediction (km_baseline) is one bin: splitting identical predictions would only make arbitrary groups.
    """
    order = np.argsort(pred, kind='stable')
    bins = 1 if len(np.unique(pred)) == 1 else min(n_bins, len(order))
    rows = []
    for idx in np.array_split(order, bins):
        if len(idx) == 0:
            continue
        rows.append({'n': int(len(idx)), 'median_pred_median': float(np.median(pred[idx])),
                     'min_pred': float(np.min(pred[idx])), 'max_pred': float(np.max(pred[idx])),
                     'km_median': km_median(time[idx], event[idx])})
    return rows


def to_null(obj):
    """Replace NaN floats with None so the JSON is strict (NaN -> null)."""
    if isinstance(obj, dict):
        return {k: to_null(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_null(v) for v in obj]
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def plot_deciles(tables, d, path):
    fig, ax = plt.subplots(figsize=(5.5, 5))
    hi = 0
    for name, marker in (('cox_cs', 'o'), ('km_baseline', 's')):
        rows = tables[name]
        x = np.array([r['median_pred_median'] for r in rows])
        y = np.array([r['km_median'] for r in rows])
        ok = np.isfinite(y)
        ax.plot(x[ok], y[ok], marker=marker, linestyle='-' if name == 'cox_cs' else 'none', label=name)
        if (~ok).any():
            ax.plot(x[~ok], np.full((~ok).sum(), GRID_MAX - d), marker='^', linestyle='none', color='grey',
                    label='KM median not reached')
        hi = max(hi, np.nanmax(np.r_[x, y[ok], 1]))
    ax.plot([0, hi], [0, hi], color='black', linewidth=0.8, linestyle=':')
    ax.set_xlabel('predicted median remaining stay (days, API output; median per decile)')
    ax.set_ylabel('Kaplan-Meier median of observed remaining stay (days)')
    ax.set_title(f'Served median vs observed, validation, day {d}')
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    return fig


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--no-wandb', action='store_true')
    p.add_argument('--check-served-m1', action='store_true',
                   help='also predict with the served MS2 M1 file and assert identical medians')
    p.add_argument('--out-dir', type=Path, default=OUT_DIR)
    args = p.parse_args(argv)

    data_dir = materialize_data(DATA_URI, include_test=False)  # test files are not downloaded
    train, val, test = load_splits(data_dir, include_test=False)
    assert test is None
    features = load_validation_features(Path(data_dir)).set_index('episode_id', drop=False)

    model_dirs = {k: io_utils.materialize(v) for k, v in MODELS.items()}
    preprocessor = load_artifact(model_dirs['cox_cs'] / 'preprocessor.joblib')
    cox = load_artifact(model_dirs['cox_cs'] / 'model.joblib').model  # CauseSpecificCox, the served class
    km = load_artifact(model_dirs['km_baseline'] / 'model.joblib')
    served_m1 = None
    if args.check_served_m1:
        import tempfile
        local = Path(tempfile.mkdtemp(prefix='served_m1_')) / 'M1.joblib'
        io_utils._fs().get(SERVED_M1_URI, str(local))
        if io_utils.fingerprint(str(local)) != SERVED_M1_URI.rsplit('/', 2)[-2] + SERVED_M1_URI.rsplit('/', 1)[-1]:
            raise ValueError('served M1 checksum mismatch')
        served_m1 = load_artifact(local)

    metrics, tables, extra = {}, {}, {}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    figures = {}
    for d in LANDMARKS:
        keep, lm = landmark_subset(val.labels, d)
        ids = lm.episode_id.astype(str).to_numpy()
        time, event = lm.time.to_numpy(float), lm.event_type.to_numpy(int)
        G, _ = em.censoring_km(time, event)
        _, train_lm = landmark_subset(train.labels, d)
        train_time, train_event = train_lm.time.to_numpy(float), train_lm.event_type.to_numpy(int)
        inputs = served_records(features.loc[ids], d)

        preds = {'cox_cs': unpack(predict_animals(inputs, preprocessor, cox))}
        if served_m1 is not None:
            m1 = unpack(predict_animals(inputs, preprocessor, served_m1))
            same = all(np.array_equal(a, b, equal_nan=True) for a, b in zip(preds['cox_cs'], m1))
            if not same:
                raise AssertionError(f'served M1 and jdimt3hz medians differ at d={d}')
            extra[f'served_m1_identical_d{d}'] = True
        km_adopt, km_other, _ = km.predict_curves(val, grid=np.arange(GRID_MAX + 1))
        preds['km_baseline'] = unpack(prediction_outputs(ids, km_adopt[keep], km_other[keep], np.full(len(ids), d)))

        tables_d = {}
        for name, (median, bound) in preds.items():
            inside, beyond = np.isfinite(median), np.isfinite(bound)
            k = f'{name}/d{d}/'
            metrics.update({
                k + 'n': int(len(ids)),
                k + 'n_within_window': int(inside.sum()),
                k + 'n_lower_bound': int(beyond.sum()),
                k + 'median_exceed_rate': ipcw_exceed_rate(time, event, median, inside, G),
                k + 'lower_bound_exceed_rate': ipcw_exceed_rate(time, event, bound, beyond, G),
                k + 'median_of_pred_medians': float(np.median(median[inside])) if inside.any() else float('nan'),
                k + 'km_median_observed': km_median(time, event),
            })
            if name == 'cox_cs':
                ranked = np.where(inside, median, bound)  # lower-bound animals ranked at their bound
                c = em.c_index_ipcw(time, event != 0, -ranked, train_time, train_event != 0, tau=GRID_MAX - d)
                metrics.update({k + 'c_index': c['c_index'], k + 'c_index_tied_risk_share': c['tied_risk_share'],
                                k + 'c_index_tau': GRID_MAX - d})
            tables_d[name] = decile_table(median[inside], time[inside], event[inside])
        tables[f'd{d}'] = tables_d
        figures[d] = plot_deciles(tables_d, d, args.out_dir / f'served_median_calibration_d{d}.png')

    result = {'description': 'Served median remaining stay (any exit) on the API 0..90 day grid, validation split',
              'data_uri': DATA_URI, 'model_runs': RUN_IDS, 'model_uris': MODELS, 'grid_max': GRID_MAX,
              'landmarks': list(LANDMARKS), 'target_median_exceed_rate': 0.5,
              'km_baseline_c_index_note': 'km_baseline gives every animal the same median, so its C is 0.5 by construction',
              'git_sha': tracking.git_sha(), 'metrics': metrics, 'deciles': tables, **extra}
    (args.out_dir / 'served_median_metrics.json').write_text(json.dumps(to_null(result), indent=2, allow_nan=False))
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in metrics.items()}, indent=1))
    print('served M1 check:', extra or 'not run')

    if not args.no_wandb:
        import wandb
        tracking._ensure_api_key()
        run = wandb.init(entity=os.environ.get('WANDB_ENTITY', 'furcast215'),
                         project=os.environ.get('WANDB_PROJECT', 'furcast215'),
                         job_type='eval', name='served-median-eval', tags=['austin_los', 'eval', 'served_median'],
                         config={'model_runs': RUN_IDS, 'model_uris': MODELS, 'data_uri': DATA_URI,
                                 'grid_max': GRID_MAX, 'landmarks': list(LANDMARKS),
                                 'git_sha': tracking.git_sha(), 'served_m1_uri': SERVED_M1_URI,
                                 'served_m1_checked': bool(extra)})
        run.log({**{f'val/{k}': v for k, v in metrics.items() if not (isinstance(v, float) and np.isnan(v))},
                 **{f'val/served_median_calibration_d{d}': wandb.Image(str(args.out_dir / f'served_median_calibration_d{d}.png'))
                    for d in LANDMARKS}})
        artifact = wandb.Artifact('austin_los-served_median_eval', type='eval')
        artifact.add_dir(str(args.out_dir))
        run.log_artifact(artifact)
        print('W&B run:', run.id, run.url)
        run.finish()


if __name__ == '__main__':
    main()
