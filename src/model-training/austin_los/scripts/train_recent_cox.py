"""Full recent-current Cox refit, internal chronological tuning, validation only.

Both cause-specific coefficient vectors AND Breslow baselines are fitted anew.
No final test targets, deployment, publishing, or validation window search.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

import joblib
import numpy as np
import pandas as pd
from sksurv.metrics import concordance_index_ipcw

from los_cox import eval_metrics as em
from los_cox.artifacts import load_artifact
from los_cox.data import load_splits
from los_cox.models.cox_cr import CauseSpecificCox, _surv
from los_cox.models.cox_cs import MIN_PATH_LENGTH, fit_chunked_path
from los_cox.models.recalibrated_cox import extract_fixed_cox, riskset_support
from los_cox.scripts.cox_final_eval import evaluate_cox_model
from los_cox.scripts.recalibrate_cox_baseline import FIT_COLUMNS, counts, digest, fit_selected, verify_inputs, write_json
from los_cox.scripts.run_landmark_eval import landmark_subset
from los_cox.temporal_cohorts import animal_disjoint_calibration, recensor_asof, select_period


def select_internal_alpha(model, X, labels, reference, tau, tolerance=.002):
    """Strongest finite path alpha within tolerance of best, using only train folds."""
    tables = []
    for cause, code in (('adopt', 1), ('other', 2)):
        fitted = getattr(model, 'm_' + cause)
        scores = np.array([concordance_index_ipcw(_surv(reference, code), _surv(labels, code),
                            fitted.predict(X, alpha=a), tau=tau)[0] for a in fitted.alphas_])
        if not np.isfinite(scores).all():
            raise ValueError('Internal alpha scores are undefined; do not consult frozen validation')
        chosen = int(np.flatnonzero(scores >= scores.max() - tolerance)[0])
        setattr(model, 'alpha_' + cause, float(fitted.alphas_[chosen]))
        tables.append(pd.DataFrame({'cause': cause, 'alpha': fitted.alphas_, 'tau': tau,
                      'internal_c_index': scores, 'selected': np.arange(len(scores)) == chosen,
                      'nonzero_coefficients': (fitted.coef_ != 0).sum(axis=0)}))
        print(f'[alpha] {cause}: {fitted.alphas_[chosen]:.8g}, C={scores[chosen]:.6f}, tau={tau}', flush=True)
    return pd.concat(tables, ignore_index=True)


def choose_candidate(reference, candidate, day90_count, minimum_improvement=.02):
    """Conservative predeclared practical gate; not a statistical significance test."""
    failures, reductions = [], []
    if day90_count < 30:
        failures.append('recent training day90 risk set below 30')
    for d in (0, 30):
        old, new = reference['metrics'][f'd{d}'], candidate['metrics'][f'd{d}']
        a, b = old['finite_median']['exceed_rate'], new['finite_median']['exceed_rate']
        ca = old['c_index_any_exit_ranked_median'].get('c_index')
        cb = new['c_index_any_exit_ranked_median'].get('c_index')
        if any(x is None or not np.isfinite(x) for x in (a, b, ca, cb)):
            failures.append(f'd{d}: required metric undefined')
            continue
        reduction = abs(a - .5) - abs(b - .5)
        reductions.append(reduction)
        if reduction <= 0:
            failures.append(f'd{d}: median calibration did not improve')
        if cb < ca - 1e-12:
            failures.append(f'd{d}: C-index declined')
        if new['n_lower_bound'] / new['n_at_risk'] > old['n_lower_bound'] / old['n_at_risk'] + 1e-12:
            failures.append(f'd{d}: lower-bound fraction increased')
        if new['n_invalid']:
            failures.append(f'd{d}: invalid served output')
    if not reductions or max(reductions) < minimum_improvement:
        failures.append('no landmark improves median calibration by at least 2 percentage points')
    return {'selected': 'recent_full_refit' if not failures else 'served_jdimt3hz',
            'failed_gates': failures, 'absolute_error_reductions': reductions,
            'decision_uses_test': False, 'statistical_significance_claim': False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir', type=Path, required=True)
    p.add_argument('--reference-model-dir', type=Path, required=True)
    p.add_argument('--reference-check', type=Path, required=True)
    p.add_argument('--protocol', type=Path, required=True)
    p.add_argument('--out-dir', type=Path, required=True)
    args = p.parse_args(argv)
    if args.out_dir.exists():
        raise FileExistsError('Preserve old runs; use a fresh output directory')
    args.out_dir.mkdir(parents=True)
    started, stamp = time.monotonic(), datetime.now(timezone.utc).isoformat()
    protocol_bytes = args.protocol.read_bytes()
    plan = json.loads(protocol_bytes)
    manifest, inputs = verify_inputs(args.data_dir)
    reference_check = json.loads(args.reference_check.read_text())
    if reference_check['status'] != 'passed' or manifest['dvc_md5'] != reference_check['data_dvc_md5']:
        raise ValueError('Unverified current-v1 reference')
    reference_path = args.reference_model_dir / 'model.joblib'
    prep_path = args.data_dir / 'train_fitted_preprocessor.joblib'
    if digest(reference_path) != reference_check['model_sha256'] or digest(prep_path) != reference_check['preprocessor_sha256']:
        raise ValueError('Reference model/preprocessor identity mismatch')
    if (args.reference_model_dir / 'preprocessor.joblib').read_bytes() != prep_path.read_bytes():
        raise ValueError('Reference artifact pairing mismatch')
    names = json.loads((args.data_dir / 'feature_names.json').read_text())
    prep = load_artifact(prep_path)
    if len(names) != 86 or list(prep.get_feature_names_out()) != names:
        raise ValueError('Expected exact current-v1 86-column representation')
    train, val, test = load_splits(args.data_dir, include_test=False)
    assert test is None
    selected = select_period(train.labels, plan['window_start'], plan['window_end_exclusive'])
    main_labels, main_audit = recensor_asof(selected, plan['main_fit_asof'])
    inner_labels, inner_audit = recensor_asof(select_period(selected, end=plan['inner_fit_asof']), plan['inner_fit_asof'])
    holdout_labels, holdout_audit = recensor_asof(select_period(selected, plan['inner_holdout_start'],
                                      plan['inner_holdout_end_exclusive']), plan['inner_holdout_asof'])
    holdout_labels, overlap = animal_disjoint_calibration(holdout_labels, inner_labels)
    cohorts = {'main': counts(main_labels), 'inner_fit': counts(inner_labels), 'inner_holdout': counts(holdout_labels)}
    if {name: value['rows'] for name, value in cohorts.items()} != plan['selected_train_counts']:
        raise ValueError('Train cohort differs from the pre-validation window audit')
    audit = {'counts': cohorts, 'recensoring': {'main': main_audit, 'inner': inner_audit, 'holdout': holdout_audit},
             'inner_animal_exclusions': overlap}
    write_json(args.out_dir / 'cohorts.json', audit)
    print(json.dumps(cohorts, indent=2), flush=True)
    X_inner, X_holdout, X_main = (train.X[x.index] for x in (inner_labels, holdout_labels, main_labels))
    inner_clean, holdout_clean, main_clean = (x.loc[:, FIT_COLUMNS] for x in (inner_labels, holdout_labels, main_labels))
    inner_model = CauseSpecificCox(l1_ratio=plan['l1_ratio'], max_iter=plan['max_iter'])
    inner_model.fit(X_inner, inner_clean)
    for cause, code in (('adopt', 1), ('other', 2)):
        fitted = getattr(inner_model, 'm_' + cause)
        if len(fitted.alphas_) < MIN_PATH_LENGTH:
            setattr(inner_model, 'm_' + cause, fit_chunked_path(fitted, X_inner, _surv(inner_clean, code),
                                                            plan['l1_ratio'], plan['max_iter']))
    alpha_table = select_internal_alpha(inner_model, X_holdout, holdout_clean, inner_clean,
                                        plan['alpha_selection_tau_days'])
    alpha_table.to_csv(args.out_dir / 'internal_alpha_path.csv', index=False)
    alphas = {cause: getattr(inner_model, 'alpha_' + cause) for cause in ('adopt', 'other')}
    print('[phase] full recent refit: both coefficient vectors and baselines', flush=True)
    native = fit_selected(X_main, main_clean, alphas, plan['l1_ratio'], plan['max_iter'])
    recent = extract_fixed_cox(native)
    for a, b in zip(native.predict_curves(X_main), recent.predict_curves(X_main)):
        np.testing.assert_allclose(a, b, rtol=1e-11, atol=1e-12)
    support = riskset_support(recent, X_main, main_clean.time, main_clean.event_type, min_at_risk=30)
    support.to_csv(args.out_dir / 'recent_riskset_support.csv', index=False)
    directory = args.out_dir / 'recent_model'; directory.mkdir()
    joblib.dump(recent, directory / 'model.joblib')
    reloaded = load_artifact(directory / 'model.joblib')
    for a, b in zip(recent.predict_curves(X_main), reloaded.predict_curves(X_main)):
        np.testing.assert_array_equal(a, b)
    shutil.copyfile(prep_path, directory / 'preprocessor.joblib')
    shutil.copyfile(args.data_dir / 'feature_names.json', directory / 'feature_names.json')
    write_json(directory / 'schema.json', {'model': 'recent_full_cox', 'n_features': 86, 'feature_names': names,
               'coefficient_offset_alpha_sha256': recent.coefficient_hash(), 'alphas': alphas,
               'target': 'conditional median remaining stay until any exit; API daily grid 0..90'})
    reference = load_artifact(reference_path)
    reference = reference.model if not hasattr(reference, 'm_adopt') else reference
    original = extract_fixed_cox(reference)
    changed = [not np.array_equal(a, b) for a, b in zip(original.coefs, recent.coefs)]
    if not all(changed):
        raise AssertionError('Full refit must estimate both causes anew; investigate unchanged coefficients')
    sinks = [{}, {}]
    print('[phase] one matched validation comparison, no M1/version-audit rerun', flush=True)
    old_eval = evaluate_cox_model(reference, prep, val, train, args.out_dir / 'served_validation', prediction_sink=sinks[0])
    new_eval = evaluate_cox_model(reloaded, prep, val, train, args.out_dir / 'recent_validation', prediction_sink=sinks[1])
    common = {}
    for d in (0, 30):
        if abs(old_eval['metrics'][f'd{d}']['finite_median']['exceed_rate'] - reference_check['actual'][str(d)]) > 1e-8:
            raise AssertionError('Served reference no longer matches the verified version; resolve before selection')
        _, lm = landmark_subset(val.labels, d)
        mask = sinks[0][f'd{d}']['inside'] & sinks[1][f'd{d}']['inside']
        G, _ = em.censoring_km(lm.time.to_numpy(float), lm.event_type.to_numpy(int))
        from los_cox.scripts.eval_served_median import ipcw_exceed_rate
        common[f'd{d}'] = {'n': int(mask.sum()), **{name: ipcw_exceed_rate(lm.time.to_numpy(float),
             lm.event_type.to_numpy(int), sink[f'd{d}']['median'], mask, G) for name, sink in zip(('served', 'recent'), sinks)}}
    day90 = int((main_clean.time >= 90).sum())
    decision = choose_candidate(old_eval, new_eval, day90)
    for name, group in common.items():
        if not np.isfinite(group['recent']) or abs(group['recent']-.5) > abs(group['served']-.5) + 1e-12:
            decision['failed_gates'].append(name + ': common-finite calibration did not preserve improvement')
    if decision['failed_gates']:
        decision['selected'] = 'served_jdimt3hz'
    if verify_inputs(args.data_dir)[1] != inputs or args.protocol.read_bytes() != protocol_bytes:
        raise AssertionError('Frozen inputs/protocol changed during run')
    result = {'status': 'completed_validation_selection_only', 'code_commit': subprocess.check_output(
              ['git', 'rev-parse', 'HEAD'], text=True).strip(), 'started_at': stamp,
              'elapsed_seconds': time.monotonic() - started, 'protocol_sha256': hashlib.sha256(protocol_bytes).hexdigest(),
              'data_dvc_md5': manifest['dvc_md5'], 'inputs': inputs, 'cohorts': audit, 'alphas': alphas,
              'recent_model_directory': str(directory), 'recent_model_sha256': digest(directory / 'model.joblib'),
              'reference_model_sha256': digest(reference_path), 'both_cause_coefficients_changed': changed,
              'recent_coefficient_offset_alpha_sha256': recent.coefficient_hash(), 'reload_exact': True,
              'support_30_60_90': {str(d): int((main_clean.time >= d).sum()) for d in (30, 60, 90)},
              'served_validation': old_eval, 'recent_validation': new_eval, 'common_finite': common,
              'decision': decision, 'test_read_or_scored': False}
    (args.out_dir / 'protocol.json').write_bytes(protocol_bytes)
    write_json(args.out_dir / 'result.json', result)
    print(json.dumps(decision, indent=2), flush=True)


if __name__ == '__main__':
    main()
