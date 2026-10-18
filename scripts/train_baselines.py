"""Train B0b and M1 on train only; tune M1's alpha on validation; save validation predictions.

python scripts/train_baselines.py   then   python scripts/run_eval.py
The test split is never loaded.
"""
import json
import random
import sys
import time
from pathlib import Path
import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data_io import SRC, load_train_validation  # noqa: E402
from src.models.b0_lookup import GroupLookupCIF  # noqa: E402
from src.models.base import curves_to_outputs, self_check  # noqa: E402
from src.models.cox_cr import CauseSpecificCox, ph_check_plots  # noqa: E402

SEED = 42
OUT = ROOT / 'results/baseline_v1'
PRED, MODELS, COEF, FIG = OUT / 'predictions', OUT / 'models', OUT / 'coef_tables', OUT / 'figures'


def save_curves(name, ids, cifs):
    for suffix, arr in zip(('cif1', 'cif2', 'surv'), cifs):
        np.save(PRED / f'{name}_{suffix}.npy', arr)
    curves_to_outputs(ids, cifs[0], cifs[2]).to_csv(PRED / f'{name}_validation.csv', index=False)


def main():
    random.seed(SEED)
    np.random.seed(SEED)
    for d in (PRED, MODELS, COEF, FIG):
        d.mkdir(parents=True, exist_ok=True)
    (X_tr, y_tr, raw_tr), (X_va, y_va, raw_va) = load_train_validation()
    feature_names = json.loads((SRC / 'feature_names.json').read_text())
    print(f'train n={len(y_tr)}, validation n={len(y_va)}, features={X_tr.shape[1]}')
    log = {}

    lookups = {'B0b': GroupLookupCIF(['intake_type', 'sex_unknown'], ['intake_type'])}
    for name, model in lookups.items():
        t0 = time.time()
        model.fit(X_tr, y_tr, raw_tr)
        cifs, usage = model.predict_curves_with_usage(raw_va)
        self_check(*cifs, tol_sum=1e-9, name=name)
        save_curves(name, y_va.episode_id, cifs)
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
    joblib.dump(m1, MODELS / 'M1.joblib')
    m1.coef_table(feature_names).to_csv(COEF / 'm1_coef.csv', index=False)
    m1.alpha_path_.to_csv(COEF / 'm1_alpha_path.csv', index=False)
    ph_check_plots(y_tr, raw_tr, FIG)
    path = m1.alpha_path_
    log['M1'] = {'seconds': time.time() - t0, 'alpha_adopt': m1.alpha_adopt, 'alpha_other': m1.alpha_other,
                 'selected_path_index': {e: int(path[(path.event == e) & path.selected].path_index.iloc[0]) for e in ('adopt', 'other')},
                 'path_length': {e: int((path.event == e).sum()) for e in ('adopt', 'other')}, 'p_adopt_summary': summary}
    print(f'[M1] fit+select+predict {log["M1"]["seconds"]:.1f}s; {log["M1"]["selected_path_index"]} of {log["M1"]["path_length"]}')
    (OUT / 'train_log.json').write_text(json.dumps(log, indent=2, default=str))


if __name__ == '__main__':
    main()
