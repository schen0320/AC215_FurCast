"""Train the unchanged baseline models on train and save validation outputs.

Run with scripts/run_product_v1.py for the full configured phase-one pipeline.
The test split is never loaded.
"""
import json
import argparse
import random
import sys
import time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eval_metrics as em  # noqa: E402
from furcast_data import CURRENT_CUTOFFS  # noqa: E402
from src.data_io import SRC, load_train_validation, results_dir  # noqa: E402
from src.models.b0_lookup import GroupLookupCIF  # noqa: E402
from src.models.base import curves_to_outputs, self_check  # noqa: E402
from src.models.cox_cr import CauseSpecificCox, ph_check_plots  # noqa: E402
from src.models.ridge_days import RidgeDays  # noqa: E402
from src.paths import load_config  # noqa: E402

OUT = results_dir() / 'product_v1'
PRED, MODELS, COEF, FIG = OUT / 'predictions', OUT / 'models', OUT / 'coef_tables', OUT / 'figures'


def save_curves(name, ids, cifs):
    for suffix, arr in zip(('cif1', 'cif2', 'surv'), cifs):
        np.save(PRED / f'{name}_{suffix}.npy', arr)
    curves_to_outputs(ids, cifs[0], cifs[2]).to_csv(PRED / f'{name}_validation.csv', index=False)


def save_product_curves(curve_dir, name, ids, cifs):
    np.savez_compressed(curve_dir / f'{name}_val.npz', episode_id=np.asarray(ids, dtype=str),
                        cif_adopt=cifs[0], cif_other=cifs[1], survival=cifs[2], grid=np.arange(91))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    seed = int(config['seed'])
    random.seed(seed)
    np.random.seed(seed)
    for d in (PRED, MODELS, COEF, FIG):
        d.mkdir(parents=True, exist_ok=True)
    product_curve_dir = OUT / 'curves'
    product_curve_dir.mkdir(parents=True, exist_ok=True)
    (X_tr, y_tr, raw_tr), (X_va, y_va, raw_va) = load_train_validation()
    feature_names = json.loads((SRC / 'feature_names.json').read_text())
    print(f'train n={len(y_tr)}, validation n={len(y_va)}, features={X_tr.shape[1]}')
    log = {}

    population_cifs = em.aalen_johansen_cif(y_tr.time, y_tr.event_type, np.arange(91))
    population_cifs = tuple(np.tile(curve, (len(y_va), 1)) for curve in population_cifs)
    save_product_curves(product_curve_dir, 'population_average', y_va.episode_id, population_cifs)

    lookups = {'B0b': GroupLookupCIF(['intake_type', 'sex_unknown'], ['intake_type'])}
    for name, model in lookups.items():
        t0 = time.time()
        model.fit(X_tr, y_tr, raw_tr)
        cifs, usage = model.predict_curves_with_usage(raw_va)
        self_check(*cifs, tol_sum=1e-9, name=name)
        save_curves(name, y_va.episode_id, cifs)
        save_product_curves(product_curve_dir, 'lookup', y_va.episode_id, cifs)
        joblib.dump(model, MODELS / f'{name}.joblib')
        sizes = model.group_sizes()
        log[name] = {'seconds': time.time() - t0, 'validation_usage': usage,
                     'group_sizes': {lvl: {str(k): v for k, v in d.items()} for lvl, d in sizes.items()}}
        print(f'[{name}] fit+predict {log[name]["seconds"]:.1f}s; groups={len(sizes["full"])} full / {len(sizes["fallback"])} fallback; '
              f'validation served by {usage}')

    t0 = time.time()
    m1 = CauseSpecificCox().fit(X_tr, y_tr)
    m1.select_alpha(X_va, y_va, y_tr)
    cifs = m1.predict_curves(X_va)
    summary = self_check(*cifs, tol_sum=0.02, name='M1')
    save_curves('M1', y_va.episode_id, cifs)
    save_product_curves(product_curve_dir, 'cs_cox', y_va.episode_id, cifs)
    joblib.dump(m1, MODELS / 'M1.joblib')
    m1.coef_table(feature_names).to_csv(COEF / 'm1_coef.csv', index=False)
    m1.alpha_path_.to_csv(COEF / 'm1_alpha_path.csv', index=False)
    ph_check_plots(y_tr, raw_tr, FIG)
    path = m1.alpha_path_
    log['M1'] = {'seconds': time.time() - t0, 'alpha_adopt': m1.alpha_adopt, 'alpha_other': m1.alpha_other,
                 'selected_path_index': {e: int(path[(path.event == e) & path.selected].path_index.iloc[0]) for e in ('adopt', 'other')},
                 'path_length': {e: int((path.event == e).sum()) for e in ('adopt', 'other')}, 'p_adopt_summary': summary}
    print(f'[M1] fit+select+predict {log["M1"]["seconds"]:.1f}s; {log["M1"]["selected_path_index"]} of {log["M1"]["path_length"]}')

    t0 = time.time()
    ridge = RidgeDays().fit(X_tr, y_tr)
    ridge_pred = ridge.predict_days(X_va)
    pd.DataFrame({'episode_id': y_va.episode_id, 'pred_days': ridge_pred}).to_csv(
        PRED / 'ridge_validation.csv', index=False)
    joblib.dump(ridge, MODELS / 'ridge_days.joblib')
    ridge_summary = {'min': float(ridge_pred.min()), 'median': float(np.median(ridge_pred)),
                     'max': float(ridge_pred.max()), 'over_90': int((ridge_pred > 90).sum())}
    ridge.alpha_path_.to_csv(COEF / 'ridge_alpha_path.csv', index=False)
    log['Ridge'] = {'seconds': time.time() - t0, 'alpha': ridge.alpha_, 'n_train_adopted': ridge.n_train_,
                    'cv_scores': ridge.alpha_path_.to_dict('records'), 'prediction_summary': ridge_summary}
    print(f'[Ridge] alpha={ridge.alpha_}; n={ridge.n_train_}; validation days={ridge_summary}')

    train_admitted_on_or_before = (pd.Timestamp(CURRENT_CUTOFFS['train']).tz_convert('UTC')
                                   - pd.DateOffset(days=90))
    prediction_time = pd.to_datetime(y_tr.prediction_time, utc=True)
    complete_mask = ((prediction_time <= train_admitted_on_or_before).to_numpy()
                     & (y_tr.event_type.to_numpy() == 1) & (y_tr.time.to_numpy() <= 90))
    t0 = time.time()
    ridge_complete = RidgeDays().fit(X_tr[complete_mask], y_tr.loc[complete_mask].reset_index(drop=True))
    complete_pred = ridge_complete.predict_days(X_va)
    pd.DataFrame({'episode_id': y_va.episode_id, 'pred_days': complete_pred}).to_csv(
        PRED / 'ridge_complete_followup_validation.csv', index=False)
    joblib.dump(ridge_complete, MODELS / 'ridge_complete_followup.joblib')
    ridge_complete.alpha_path_.to_csv(COEF / 'ridge_complete_followup_alpha_path.csv', index=False)
    log['Ridge_complete_followup'] = {
        'seconds': time.time() - t0, 'alpha': ridge_complete.alpha_, 'n_train_adopted': ridge_complete.n_train_,
        'admitted_on_or_before_utc': str(train_admitted_on_or_before),
        'cv_scores': ridge_complete.alpha_path_.to_dict('records'),
    }
    print(f'[Ridge complete-follow-up] alpha={ridge_complete.alpha_}; n={ridge_complete.n_train_}')

    (OUT / 'train_log.json').write_text(json.dumps(log, indent=2, default=str))


if __name__ == '__main__':
    main()
