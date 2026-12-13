"""Fail-closed Austin promotion policy and matched serving-metric evaluation."""
import math


def gate(candidate, incumbent, *, compatible, simulated, tolerance=1e-10):
    reasons, checks, improvements = [], [], []
    if not compatible:
        reasons.append('serving compatibility failed')
    if incumbent is None:
        reasons.append('verified incumbent required; no automatic bootstrap')
    for model in ('cox_cs', 'lgbm'):
        keys = ('c_index', 'median_exceed_rate') if model == 'cox_cs' else (
            'brier_adopt_30d', 'bss_adopt_30d', 'citl_adopt_30d')
        for d in (0, 30):
            for name in keys:
                key = f'd{d}/{name}'
                c = candidate.get(model, {}).get(key)
                b = (incumbent or {}).get(model, {}).get(key)
                valid = all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                            for v in (c, b))
                passed = False
                if valid:
                    if name == 'c_index':
                        passed = .5 < c <= 1 and c + tolerance >= b
                        improvements.append(c > b + tolerance)
                    elif name == 'bss_adopt_30d':
                        passed = 0 < c <= 1
                    elif name == 'median_exceed_rate':
                        passed = 0 <= c <= 1 and abs(c - .5) <= abs(b - .5) + tolerance
                    elif name == 'citl_adopt_30d':
                        passed = -1 <= c <= 1 and abs(c) <= abs(b) + tolerance
                    else:
                        passed = c >= 0 and c <= b + tolerance
                        improvements.append(c < b - tolerance)
                checks.append({'model': model, 'metric': key, 'candidate': c, 'incumbent': b, 'passed': passed})
                if not passed:
                    reasons.append(f'{model}/{key}: missing, invalid, below floor or regressed')
    if not any(improvements):
        reasons.append('no primary metric improvement')
    return {'policy_passed': not reasons, 'eligible_for_deployment': not reasons and not simulated,
            'simulated': simulated, 'reasons': reasons, 'checks': checks,
            'simulation_block': 'simulation cannot be promoted' if simulated else None}


def score(bundle, models, *, allow_historical=False):
    """Both releases see identical raw promotion rows and current training reference.

    Historical replay requires an explicit opt-in and cannot authorize deployment.
    Each release transforms raw rows with its own fitted preprocessor.
    """
    import json
    from pathlib import Path
    import numpy as np
    from scipy import sparse
    from los_cox.artifacts import load_artifact
    from los_cox.data import Split, load_splits
    from los_cox import eval_metrics as em
    from los_cox.evaluate import _landmark_metrics
    from los_cox.models.km_baseline import KMBaseline
    from los_cox.scripts.run_landmark_eval import landmark_subset
    from los_cox.scripts.eval_served_median import served_records, unpack, ipcw_exceed_rate
    from los_cox_deploy.scripts.predict_sample import predict_animals
    from los_cox_data.furcast_data import AAC_FEATURES

    audit = json.loads((Path(bundle) / 'audit.json').read_text())
    historical = allow_historical and audit.get('evaluation_purpose') == 'historical-replay'
    if audit.get('split_roles', {}).get('test') != 'NEW promotion cohort' and not historical:
        raise ValueError('Refusing to evaluate a historical or unidentified test bundle')
    train, _, promotion = load_splits(bundle, include_test=True)
    null_a, null_o, _ = KMBaseline().fit(train).predict_curves(promotion)
    result = {}
    for name, directory in models.items():
        directory = Path(directory)
        model = load_artifact(directory / 'model.joblib')
        prep = load_artifact(directory / 'preprocessor.joblib')
        matrix = prep.transform(promotion.raw[AAC_FEATURES])
        if sparse.issparse(matrix):
            matrix = matrix.toarray()
        own = Split(np.asarray(matrix), promotion.labels, promotion.raw, prep.get_feature_names_out().tolist())
        metrics = {}
        for d in (0, 30):
            keep, lm = landmark_subset(promotion.labels, d)
            time, event = lm.time.to_numpy(float), lm.event_type.to_numpy(int)
            if not len(lm) or not np.any(time > 30):
                raise ValueError(f'insufficient_evaluation_support at d{d}')
            if name == 'lgbm':
                p = model.predict_adopt_prob(own, d, 30)
                if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
                    raise ValueError('Invalid adoption predictions')
                metrics.update(_landmark_metrics(p, null_a, null_o, promotion, train, d, 30))
            else:
                underlying = getattr(model, 'model', model)
                inputs = served_records(promotion.raw.loc[keep], d)
                med, bound = unpack(predict_animals(inputs, prep, underlying))
                inside = np.isfinite(med)
                if not np.all(inside | np.isfinite(bound)):
                    raise ValueError('Invalid served median')
                G, _ = em.censoring_km(time, event)
                _, ref = landmark_subset(train.labels, d)
                c = em.c_index_ipcw(time, event != 0, -np.where(inside, med, bound),
                                    ref.time.to_numpy(float), ref.event_type.to_numpy(int) != 0, tau=90-d)
                metrics[f'd{d}/c_index'] = c['c_index']
                metrics[f'd{d}/median_exceed_rate'] = ipcw_exceed_rate(time, event, med, inside, G)
        result[name] = {k: float(v) if np.isfinite(v) else None for k, v in metrics.items()}
    return result


def check_fit_overlap(models, promotion_labels, *, allow_incomplete=False):
    """Require hash-pinned fit provenance for every model, including the incumbent."""
    import json
    from pathlib import Path
    from los_cox.retrain import animal_token
    heldout = {animal_token(value) for value in promotion_labels.animal_id}
    for name, directory in models.items():
        path = Path(directory) / 'fit_provenance.json'
        if not path.exists():
            raise ValueError(f'{name}: verified train/validation provenance required')
        provenance = json.loads(path.read_text())
        if provenance.get('complete') is not True and not allow_incomplete:
            raise ValueError(f'{name}: incomplete fit provenance')
        overlap = heldout.intersection(provenance['train_validation_animal_sha256'])
        if overlap:
            raise ValueError(f'{name}: promotion animals overlap fit/validation data ({len(overlap)})')


def paired_brier_uncertainty(bundle, candidate, incumbent, *, repeats=200, seed=42):
    """Animal-cluster paired bootstrap of the actual IPCW Brier metric.

    Both models use exactly the same resampled animals. This checks improvement
    uncertainty; it is not a significance claim for every calibration metric.
    """
    import numpy as np
    from los_cox.data import Split, load_splits
    from los_cox.artifacts import load_artifact
    from los_cox.evaluate import _landmark_metrics
    from los_cox.models.km_baseline import KMBaseline
    from los_cox_data.furcast_data import AAC_FEATURES
    from pathlib import Path
    from scipy import sparse

    train, _, evaluation = load_splits(bundle, include_test=True)
    animals = evaluation.labels.animal_id.astype(str).to_numpy()
    unique = np.unique(animals)
    rng = np.random.default_rng(seed)
    null_a, null_o, _ = KMBaseline().fit(train).predict_curves(evaluation)
    predictions = []
    for directories in (candidate, incumbent):
        directory = Path(directories['lgbm'])
        prep = load_artifact(directory / 'preprocessor.joblib')
        model = load_artifact(directory / 'model.joblib')
        matrix = prep.transform(evaluation.raw[AAC_FEATURES])
        if sparse.issparse(matrix):
            matrix = matrix.toarray()
        own = Split(np.asarray(matrix), evaluation.labels, evaluation.raw, prep.get_feature_names_out().tolist())
        predictions.append({d: model.predict_adopt_prob(own, d, 30) for d in (0, 30)})
    # predict_adopt_prob returns one probability for every input row; metric
    # helper applies the landmark risk set itself.
    draws = {0: [], 30: []}
    groups = {a: np.flatnonzero(animals == a) for a in unique}
    for _ in range(repeats):
        indices = np.concatenate([groups[a] for a in rng.choice(unique, len(unique), replace=True)])
        sample = Split(evaluation.X[indices], evaluation.labels.iloc[indices].reset_index(drop=True),
                       evaluation.raw.iloc[indices].reset_index(drop=True), evaluation.feature_names)
        for d in (0, 30):
            values = [_landmark_metrics(p[d][indices], null_a[indices], null_o[indices], sample, train, d, 30)[f'd{d}/brier_adopt_30d']
                      for p in predictions]
            difference = values[1] - values[0]  # positive: candidate improves
            if np.isfinite(difference):
                draws[d].append(float(difference))
    intervals = {}
    for d, values in draws.items():
        if len(values) < max(30, int(.9 * repeats)):
            raise ValueError('Insufficient valid bootstrap replicates')
        intervals[f'd{d}/brier_improvement'] = dict(zip(('lower', 'upper'),
                                                       map(float, np.quantile(values, [.025, .975]))))
    return {'method': 'paired animal bootstrap, percentile 95%, IPCW Brier', 'repeats': repeats,
            'seed': seed, 'intervals': intervals,
            'passed': intervals['d0/brier_improvement']['lower'] > 0}
