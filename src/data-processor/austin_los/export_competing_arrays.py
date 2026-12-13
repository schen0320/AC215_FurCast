"""Phase 1 rebuild for the competing-risks setup: step 1 inspection, cutoff-based relabeling, matrix export.

python export_competing_arrays.py   # RESULTS_DIR/austin_current -> RESULTS_DIR/austin_current_competing
"""
import argparse
import hashlib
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

def export_prepared_arrays(features, labels, split_frames, out, *, frozen_dir, audit_extra):
    """Export an explicit contract plan, fitting train only and copying frozen eval.

    This path never recalculates current splits/p99 or changes source-specific
    labels. The historical CLI below retains its existing default behavior.
    """
    from los_cox_data.export_merged_competing import (
        LABEL_COLUMNS as C_LABEL_COLUMNS, deterministic_sparse_npz,
        verify_active_labels, verify_frozen_eval,
    )
    out, frozen_dir = Path(out), Path(frozen_dir)
    if out.exists() or out.is_symlink():
        raise ValueError('Prepared export needs a new output directory')
    if out.resolve().is_relative_to(frozen_dir.resolve()) or frozen_dir.resolve().is_relative_to(out.resolve()):
        raise ValueError('Prepared output must not overlap frozen input')
    feature_guard_columns = features.columns.drop('episode_id')
    if set(feature_guard_columns) != set(AAC_FEATURES):
        raise ValueError('Prepared features must be episode_id plus exactly AAC8')
    if features.episode_id.duplicated().any() or labels.episode_id.duplicated().any():
        raise ValueError('Prepared episode IDs must be unique')
    if set(features.episode_id) != set(labels.episode_id):
        raise ValueError('Prepared feature/label membership differs')
    active = pd.concat([split_frames[name].assign(split=name) for name in ('train','validation','test')], ignore_index=True)
    verify_active_labels(active)
    for name, frame in split_frames.items():
        if list(frame.columns) != C_LABEL_COLUMNS or not np.array_equal(frame.matrix_row, np.arange(len(frame))):
            raise ValueError(f'{name}: prepared split columns or row order differ')
        if not labels.set_index('episode_id').loc[frame.episode_id, 'split'].eq(name).all():
            raise ValueError(f'{name}: prepared master membership differs')
        master_rows = labels.set_index('episode_id',drop=False).loc[frame.episode_id]
        for column in C_LABEL_COLUMNS:
            if column=='matrix_row':
                continue
            try:
                pd.testing.assert_series_equal(master_rows[column].reset_index(drop=True),
                    frame[column].reset_index(drop=True),check_names=False,check_dtype=False,
                    rtol=1e-10,atol=1e-12)
            except AssertionError as error:
                raise ValueError(f'{name}: master/split label field differs: {column}') from error
        if name in ('validation','test'):
            original = pd.read_csv(frozen_dir/f'labels_{name}.csv', dtype={'episode_id': str,'animal_id': str})
            pd.testing.assert_frame_equal(frame.reset_index(drop=True), original, check_dtype=False)
    ordered = features.set_index('episode_id').loc[active.episode_id].reset_index()
    processor, matrices = fit_competing_preprocessor(ordered, active[['episode_id','animal_id','split']])
    names = processor.get_feature_names_out().tolist()
    out.mkdir(parents=True)
    shapes = {}
    for name in ('train','validation','test'):
        frame = split_frames[name]
        matrix = deterministic_sparse_npz(out/f'X_{name}.npz', matrices[name])
        if matrix.shape != (len(frame),len(names)):
            raise ValueError('Prepared matrix/labels/feature names are not aligned')
        if name in ('validation','test'):
            shutil.copyfile(frozen_dir/f'labels_{name}.csv', out/f'labels_{name}.csv')
        else:
            frame.to_csv(out/'labels_train.csv', index=False)
        shapes[name] = list(matrix.shape)
    features[['episode_id',*AAC_FEATURES]].to_csv(out/'intake_features.csv',index=False)
    labels.to_csv(out/'labels_and_splits.csv',index=False)
    joblib.dump(processor,out/'train_fitted_preprocessor.joblib',compress=0)
    (out/'feature_names.json').write_text(json.dumps(names,indent=2)+'\n')
    report = {**audit_extra,'matrix_shapes':shapes,'feature_columns':len(names),
              'feature_inputs':AAC_FEATURES,'fit_scope':'explicit combined train only; validation/test transform only',
              'fit_episode_count':len(split_frames['train']),
              'fit_episode_membership_sha256':hashlib.sha256('\n'.join(split_frames['train'].episode_id).encode()).hexdigest(),
              'new_preprocessor_requires_new_model':True,
              'frozen_eval':verify_frozen_eval(frozen_dir,out),
              'model_training_executed':False}
    (out/'audit.json').write_text(json.dumps(report,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n')
    return report

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', type=Path, help='Directory with labels_and_splits.csv and intake_features.csv; defaults to RESULTS_DIR/austin_current')
    p.add_argument('--out', type=Path, help='New or empty directory; defaults to RESULTS_DIR/austin_current_competing')
    p.add_argument('--prepared-plan', type=Path, help='Explicit reviewed/preflight plan; does not recalculate splits')
    p.add_argument('--frozen-dir', type=Path, help='Frozen current C directory required with --prepared-plan')
    a = p.parse_args()
    if a.prepared_plan:
        if not a.frozen_dir or not a.out:
            p.error('--prepared-plan requires --frozen-dir and a new --out')
        plan = a.prepared_plan
        f = pd.read_csv(plan/'intake_features.csv',dtype={'episode_id':str})
        y = pd.read_csv(plan/'labels_and_splits.csv',dtype={'episode_id':str,'animal_id':str})
        frames = {s:pd.read_csv(plan/f'labels_{s}.csv',dtype={'episode_id':str,'animal_id':str})
                  for s in ('train','validation','test')}
        report = export_prepared_arrays(f,y,frames,a.out,frozen_dir=a.frozen_dir,
            audit_extra=json.loads((plan/'audit.json').read_text()))
        print(json.dumps({'matrix_shapes':report['matrix_shapes'],'release_ready':report.get('release_ready',False)},indent=2))
        return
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
