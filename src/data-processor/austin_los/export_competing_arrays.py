"""Phase 1 rebuild for the competing-risks setup: step 1 inspection, cutoff-based relabeling, matrix export.

python export_competing_arrays.py   # RESULTS_DIR/austin_current -> RESULTS_DIR/austin_current_competing
"""
import argparse
import json
import shutil
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from los_cox_data.furcast_data import (CURRENT_CUTOFFS, AAC_FEATURES, competing_audit, competing_split, step1_inspection, verify_competing)
from los_cox_data.train_only_preprocessing import MIN_CATEGORY_COUNT, fit_competing_preprocessor
from los_cox_data.paths import results_dir

LABEL_COLUMNS = ['episode_id','animal_id','prediction_time','censor_cutoff','event_type','time',
                 'event_cause_snapshot','duration_days_snapshot']

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', type=Path, help='Directory with labels_and_splits.csv and intake_features.csv; defaults to RESULTS_DIR/austin_current')
    p.add_argument('--out', type=Path, help='New or empty directory; defaults to RESULTS_DIR/austin_current_competing')
    a = p.parse_args()
    source = a.input or results_dir() / 'austin_current'
    out = a.out or results_dir() / 'austin_current_competing'
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'{out} is not empty; choose a new output directory')
    out.mkdir(parents=True, exist_ok=True)
    features = pd.read_csv(source/'intake_features.csv')
    raw = pd.read_csv(source/'labels_and_splits.csv')
    assert set(features.episode_id) == set(raw.episode_id)

    step1 = step1_inspection(raw, CURRENT_CUTOFFS['test'])
    labels, exclusion_info = competing_split(raw, CURRENT_CUTOFFS)
    verify_competing(labels, CURRENT_CUTOFFS)
    labels.to_csv(out/'labels_and_splits.csv', index=False)
    shutil.copy(source/'intake_features.csv', out/'intake_features.csv')  # raw categorical features for EDA and lookup models

    processor, matrices = fit_competing_preprocessor(features, labels)
    joined = features[['episode_id']].merge(labels, on='episode_id', validate='one_to_one')
    names = processor.get_feature_names_out().tolist()
    shapes = {}
    for split, values in matrices.items():
        matrix = sparse.csr_matrix(values)
        if not np.isfinite(matrix.data).all(): raise ValueError('Non-finite model input')
        y = joined.loc[joined.split.eq(split), LABEL_COLUMNS].reset_index(drop=True)
        assert len(y) == matrix.shape[0] and y.event_type.notna().all()
        y['matrix_row'] = np.arange(len(y))
        sparse.save_npz(out/f'X_{split}.npz', matrix)
        y.to_csv(out/f'labels_{split}.csv', index=False)
        shapes[split] = list(matrix.shape)
    joblib.dump(processor, out/'train_fitted_preprocessor.joblib')
    (out/'feature_names.json').write_text(json.dumps(names, indent=2))

    report = {'target': 'competing_risks_event_type(1=adoption,2=other_exit,0=censored_at_C)+time_days',
              'cutoffs_C': CURRENT_CUTOFFS, 'min_time_days': 0.5, 'fit_scope': 'train only',
              'step1_inspection': step1, 'step1_exclusions': exclusion_info,
              'split_exclusion_reasons': {str(k): int(v) for k, v in labels.loc[labels.split.eq('excluded'), 'split_exclusion_reason'].value_counts().items()},
              'splits': competing_audit(labels, CURRENT_CUTOFFS), 'matrix_shapes': shapes,
              'preprocessor': {'age_days_approx': 'median impute (+missing indicator) -> log1p -> standardize',
                               'intake_month': 'sin/cos cyclic encoding',
                               'categorical': f'most_frequent impute -> OneHotEncoder(handle_unknown=ignore, min_frequency={MIN_CATEGORY_COUNT})',
                               'input_columns': AAC_FEATURES},
              'assertions_passed': ['no animal_id shared across splits', 'all time > 0',
                                    'event!=0 rows: prediction_time + time <= C', 'censored rows: exit after C or unresolved',
                                    'feature matrix inputs restricted to allowlist']}
    (out/'audit.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps({k: report[k] for k in ['step1_exclusions', 'split_exclusion_reasons', 'splits', 'matrix_shapes']}, indent=2))

if __name__ == '__main__':
    main()