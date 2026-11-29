"""Offline, outcome-as-of-controlled Cox baseline recalibration; never loads test.

The coefficient-fitting, alpha-selection and calibration periods are specified
in a JSON protocol before validation is evaluated. Both comparison arms share
beta, offset, alpha and the frozen 86-column current-v1 preprocessor. This is
not a fully prospective preprocessing backtest: the representation and source
cohort were frozen retrospectively. No artifacts are uploaded by this script.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import warnings

import joblib
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sksurv.linear_model import CoxnetSurvivalAnalysis

from los_cox.artifacts import load_artifact
from los_cox.data import load_splits
from los_cox.models.cox_cr import CauseSpecificCox, _surv
from los_cox.models.cox_cs import MIN_PATH_LENGTH, fit_chunked_path
from los_cox.models.recalibrated_cox import clone_with_recent_baseline, extract_fixed_cox
from los_cox.scripts.cox_recalibration_eval import evaluate_pair
from los_cox.scripts.eval_served_median import to_null
from los_cox.temporal_cohorts import animal_disjoint_calibration, recensor_asof, select_period

ALLOWED_FILES = (
    'X_train.npz', 'labels_train.csv', 'X_validation.npz', 'labels_validation.csv',
    'intake_features.csv', 'feature_names.json', 'train_fitted_preprocessor.joblib',
)
FIT_COLUMNS = ['episode_id', 'animal_id', 'prediction_time', 'censor_cutoff', 'event_type', 'time']


def digest(path, algorithm='sha256'):
    return hashlib.new(algorithm, Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(to_null(value), indent=2, allow_nan=False) + '\n')


def verify_inputs(root):
    manifest = json.loads((root / 'manifest.json').read_text())
    if manifest['dataset'] != 'austin_los/current_competing':
        raise ValueError('Use current_competing/v1, not combined_competing')
    rows = {}
    for name in ALLOWED_FILES:
        path = root / name
        expected = manifest['files'][name]
        if path.stat().st_size != expected['size'] or digest(path, 'md5') != expected['md5']:
            raise ValueError(f'Published input checksum mismatch: {name}')
        rows[name] = {'size': path.stat().st_size, 'md5': expected['md5'], 'sha256': digest(path)}
    return manifest, rows


def counts(frame):
    return {'rows': len(frame), 'animals': int(frame.animal_id.nunique()),
            'event_counts': {str(k): int((frame.event_type == k).sum()) for k in (0, 1, 2)},
            'max_followup_days': float(frame.time.max()),
            'intake_start': str(frame.prediction_time.min()), 'intake_end': str(frame.prediction_time.max())}


def fit_selected(X, labels, alphas, l1_ratio, max_iter):
    """One fixed alpha per cause. Calibration/validation never enters this call."""
    model = CauseSpecificCox(l1_ratio=l1_ratio, max_iter=max_iter)
    for cause, code in (('adopt', 1), ('other', 2)):
        iters = max_iter
        for _ in range(3):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                fitted = CoxnetSurvivalAnalysis(alphas=[alphas[cause]], l1_ratio=l1_ratio,
                                                max_iter=iters, fit_baseline_model=True).fit(X, _surv(labels, code))
            for warning in caught:
                print(f'[main {cause}] {warning.message}', flush=True)
            if not any(issubclass(w.category, ConvergenceWarning) for w in caught):
                break
            iters *= 10
        else:
            raise RuntimeError(f'{cause}: fixed-alpha fit did not converge')
        if not np.any(fitted.coef_):
            raise RuntimeError(f'{cause}: fixed-alpha fit has all-zero coefficients')
        setattr(model, 'm_' + cause, fitted)
        setattr(model, 'alpha_' + cause, float(fitted.alphas_[0]))
    return model


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--protocol', type=Path, required=True)
    parser.add_argument('--reference-check', type=Path, required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out_dir.exists():
        raise FileExistsError('Use a fresh output directory; earlier evidence is retained')
    args.out_dir.mkdir(parents=True)
    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    protocol_bytes = args.protocol.read_bytes()
    protocol_hash = hashlib.sha256(protocol_bytes).hexdigest()
    protocol = json.loads(protocol_bytes)
    reference = json.loads(args.reference_check.read_text())
    if reference['status'] != 'passed' or not reference['M1_identical_at_both_landmarks']:
        raise ValueError('Reproduce the served reference model before fitting the time experiment')
    if protocol['encoded_feature_count'] != 86 or not protocol['no_window_search_on_validation']:
        raise ValueError('Expected a fixed 86-column, pre-specified protocol')
    manifest, original_inputs = verify_inputs(args.data_dir)
    if manifest['dvc_md5'] != reference['data_dvc_md5']:
        raise ValueError('Reference reproduction used a different data version')
    preprocessor_path = args.data_dir / 'train_fitted_preprocessor.joblib'
    if digest(preprocessor_path) != reference['preprocessor_sha256']:
        raise ValueError('Preprocessor differs from the reproduced served reference')
    preprocessor = load_artifact(preprocessor_path)
    names = json.loads((args.data_dir / 'feature_names.json').read_text())
    if len(names) != 86 or list(preprocessor.get_feature_names_out()) != names:
        raise ValueError('86-column preprocessor feature names/order mismatch')
    train, validation, test = load_splits(args.data_dir, include_test=False)
    assert test is None
    if train.X.shape[1] != 86 or not np.isfinite(train.X).all():
        raise ValueError('Training matrix is invalid')
    cut_a, cut_b, cut_c = (protocol[k] for k in ('inner_fit_asof', 'main_fit_asof', 'calibration_asof'))
    inner, audit_inner = recensor_asof(select_period(train.labels, end=cut_a), cut_a)
    inner_val, audit_inner_val = recensor_asof(select_period(train.labels, start=cut_a, end=cut_b), cut_b)
    inner_val, inner_disjoint = animal_disjoint_calibration(inner_val, inner)
    fitting, audit_main = recensor_asof(select_period(train.labels, end=cut_b), cut_b)
    calibration, audit_cal = recensor_asof(select_period(train.labels, start=cut_b, end=cut_c), cut_c)
    calibration, cal_disjoint = animal_disjoint_calibration(calibration, fitting)
    cohorts = {'inner_fit': counts(inner), 'inner_alpha_holdout': counts(inner_val),
               'main_fit': counts(fitting), 'recent_calibration': counts(calibration)}
    cohort_audit = {'counts': cohorts, 'recensoring': {'inner': audit_inner, 'inner_holdout': audit_inner_val,
                    'main': audit_main, 'recent': audit_cal},
                    'animal_exclusions': {'inner_holdout': inner_disjoint, 'recent': cal_disjoint}}
    write_json(args.out_dir / 'cohorts.json', cohort_audit)
    print(json.dumps(cohorts, indent=2), flush=True)
    # Row indices are original matrix positions. Snapshot trace columns are
    # deliberately removed before fitting or alpha selection.
    fit_labels = fitting.loc[:, FIT_COLUMNS].copy()
    cal_labels = calibration.loc[:, FIT_COLUMNS].copy()
    X_fit, X_cal = train.X[fitting.index], train.X[calibration.index]
    l1_ratio, max_iter = 0.1, 100000
    print('[phase] inner-train coefficient paths and internal alpha selection', flush=True)
    inner_model = CauseSpecificCox(l1_ratio=l1_ratio, max_iter=max_iter)
    inner_clean = inner.loc[:, FIT_COLUMNS]
    inner_model.fit(train.X[inner.index], inner_clean)
    path_fix = {}
    for cause, code in (('adopt', 1), ('other', 2)):
        fitted = getattr(inner_model, 'm_' + cause)
        if len(fitted.alphas_) < MIN_PATH_LENGTH:
            fitted = fit_chunked_path(fitted, train.X[inner.index], _surv(inner_clean, code), l1_ratio, max_iter)
            setattr(inner_model, 'm_' + cause, fitted)
            path_fix[cause] = 'chunked'
    alpha_path = inner_model.select_alpha(train.X[inner_val.index], inner_val.loc[:, FIT_COLUMNS], inner_clean)
    alpha_path.to_csv(args.out_dir / 'internal_alpha_path.csv', index=False)
    alphas = {cause: getattr(inner_model, 'alpha_' + cause) for cause in ('adopt', 'other')}
    print('[phase] main fit, using only outcomes observed by main_fit_asof', flush=True)
    native = fit_selected(X_fit, fit_labels, alphas, l1_ratio, max_iter)
    original = extract_fixed_cox(native)
    native_curves = native.predict_curves(X_fit)
    native_error = max(float(np.max(np.abs(a - b))) for a, b in zip(original.predict_curves(X_fit), native_curves))
    if native_error > 1e-10:
        raise AssertionError(f'Fixed-coefficient native baseline parity failed: {native_error}')
    reconstructed = clone_with_recent_baseline(original, X_fit, fit_labels.time, fit_labels.event_type)
    reconstruction_error = max(float(np.max(np.abs(a - b)))
                               for a, b in zip(original.predict_curves(X_fit), reconstructed.predict_curves(X_fit)))
    if reconstruction_error > 1e-10:
        raise AssertionError(f'Breslow reconstruction failed: {reconstruction_error}')
    print('[phase] recent-cohort baseline re-estimation, no coefficient fitting', flush=True)
    recent = clone_with_recent_baseline(original, X_cal, cal_labels.time, cal_labels.event_type,
                                       min_at_risk=int(protocol.get('diagnostic_min_at_risk', 30)))
    if recent.coefficient_hash() != original.coefficient_hash():
        raise AssertionError('Recalibration changed beta, offset or alpha')
    recent.support_.to_csv(args.out_dir / 'recent_riskset_support.csv', index=False)
    models = {'original_baseline': original, 'recent_baseline': recent}
    hashes, reloaded = {}, {}
    model_dir = args.out_dir / 'models'
    model_dir.mkdir()
    for name, model in models.items():
        path = model_dir / f'{name}.joblib'
        joblib.dump(model, path)
        reloaded[name] = joblib.load(path)
        for before, after in zip(model.predict_curves(X_cal), reloaded[name].predict_curves(X_cal)):
            np.testing.assert_array_equal(before, after)
        if reloaded[name].coefficient_hash() != original.coefficient_hash():
            raise AssertionError('Reload changed frozen coefficients')
        hashes[name] = {'sha256': digest(path), 'coefficient_offset_alpha_sha256': model.coefficient_hash()}
    shutil.copyfile(preprocessor_path, model_dir / 'preprocessor.joblib')
    shutil.copyfile(args.data_dir / 'feature_names.json', model_dir / 'feature_names.json')
    (args.out_dir / 'protocol.json').write_bytes(protocol_bytes)
    print('[phase] frozen-validation evaluation through real API prediction functions', flush=True)
    evaluation = evaluate_pair(reloaded, preprocessor, args.data_dir, args.out_dir / 'validation', fit_labels)
    if evaluation['status'] != 'evaluated':
        raise RuntimeError('Some real API predictions are invalid; inspect retained validation evidence')
    _, final_inputs = verify_inputs(args.data_dir)
    if original_inputs != final_inputs:
        raise AssertionError('Frozen input bytes changed during experiment')
    if digest(args.protocol) != protocol_hash:
        raise AssertionError('Protocol changed during experiment')
    result = {'status': 'completed', 'started_at': started_at,
              'elapsed_seconds': time.monotonic() - started,
              'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
              'protocol_sha256': protocol_hash, 'data_manifest': manifest,
              'inputs_sha256': original_inputs, 'cohorts': cohort_audit,
              'alphas': alphas, 'inner_path_fix': path_fix,
              'nonzero_coefficients': (original.coefs != 0).sum(axis=1).tolist(),
              'models': hashes, 'native_curve_max_abs_error': native_error,
              'training_breslow_reconstruction_max_abs_error': reconstruction_error,
              'reload_predictions_exact': True, 'frozen_input_bytes_unchanged': True,
              'test_loaded_or_scored': False, 'evaluation': evaluation}
    write_json(model_dir / 'schema.json', {'n_features': 86, 'feature_names': names, 'alphas': alphas,
               'coefficient_offset_alpha_sha256': original.coefficient_hash(),
               'preprocessor_sha256': digest(preprocessor_path),
               'purpose': 'Offline validation experiment only; do not pair with any old or 90-column model.'})
    write_json(args.out_dir / 'result.json', result)
    print(json.dumps(to_null({'status': 'completed', 'alphas': alphas, 'models': hashes,
                             'elapsed_seconds': result['elapsed_seconds']}), indent=2), flush=True)


if __name__ == '__main__':
    main()
