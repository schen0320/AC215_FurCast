"""Validation-only evaluation of baseline models. The test split is never read.

null is computed here from the train AJ CIF. B0b and M1 are read from
results/product_v1/predictions/{name}_cif1.npy ((n_validation, 91), rows in labels_validation.csv order,
column t = adoption CIF at day t). Models without a prediction file are skipped and reported.
"""
import json
import argparse
import sys
import warnings
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eval_metrics as em  # noqa: E402
from furcast_data import CURRENT_CUTOFFS  # noqa: E402
from src.data_io import load_split, results_dir  # noqa: E402
from src.paths import load_config  # noqa: E402

OUT = results_dir() / 'product_v1'
PRED, FIG = OUT / 'predictions', OUT / 'figures'
MODELS = ['null', 'B0b', 'M1']
MIN_GROUP_N = 50
GROUPINGS = ['intake_type', 'sex_unknown']
TRAIN_P_ADOPT_90 = 0.525  # overall train CIF_adopt(90) from the EDA
# Days are scored only on animals admitted early enough to have a full 90 days before the validation cutoff.
DAYS_ADMITTED_ON_OR_BEFORE = pd.Timestamp(CURRENT_CUTOFFS['validation']).tz_convert('UTC') - pd.DateOffset(days=int(em.H))


def clean(obj):
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        return None if not np.isfinite(obj) else float(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def load_cif(model, train, n):
    if model == 'null':
        return np.tile(em.aalen_johansen_cif(train.time, train.event_type, em.GRID)[0], (n, 1))
    path = PRED / f'{model}_cif1.npy'
    if not path.exists():
        return None
    cif = np.load(path)
    if cif.shape != (n, len(em.GRID)) or not np.isfinite(cif).all():
        raise ValueError(f'{path.name}: expected finite array of shape {(n, len(em.GRID))}, got {cif.shape}')
    if cif.min() < -1e-9 or cif.max() > 1 + 1e-9 or (np.diff(cif, axis=1) < -1e-9).any():
        raise ValueError(f'{path.name}: CIF must lie in [0, 1] and be non-decreasing in t')
    return cif


def calibration_plot(table, citl, model):
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], 'k--', lw=.8)
    ok = ~table.unreliable
    ax.scatter(table.mean_pred[ok], table.observed[ok], s=table.n[ok] / 4, alpha=.7, label='bin (size ~ n)')
    ax.scatter(table.mean_pred[~ok], table.observed[~ok], s=table.n[~ok] / 4, facecolors='none', edgecolors='r',
               label=f'unreliable (n<{em.MIN_BIN_N})')
    lim = max(table.mean_pred.max(), table.observed.max(), .1) * 1.1
    ax.set_xlim(0, lim); ax.set_ylim(0, lim)
    ax.set_xlabel('mean predicted CIF_adopt(90)'); ax.set_ylabel('observed (Aalen-Johansen) CIF_adopt(90)')
    ax.set_title(f'{model} on validation, CITL={citl:+.3f}')
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / f'calibration_{model}_t90.png', dpi=130)
    plt.close(fig)


def evaluate(model, cif, val, train, G, G_minus, null_brier, groupings, days_mask, robust_mask, robust_excluded):
    time, event = val.time.to_numpy(), val.event_type.to_numpy()
    res = {'brier': {}, 'bss': {}, 'mean_p_adopt_90': float(cif[:, em.H].mean())}
    for t in em.T_EVAL:
        res['brier'][t] = em.brier_cr(time, event, cif[:, t], t, G, G_minus)
        res['bss'][t] = em.brier_skill(res['brier'][t], null_brier[t])
    table, citl = em.calibration_table(time, event, cif[:, em.H], em.H)
    res['calibration_t90'], res['citl_t90'] = table.to_dict('records'), citl
    calibration_plot(table, citl, model)
    res['c_index'] = {
        'all': em.c_index_adopt(time, event, cif[:, em.H], train.time, train.event_type, tau=em.H),
        'robust': em.c_index_adopt(time, event, cif[:, em.H], train.time, train.event_type, tau=em.H, mask=robust_mask),
    }
    res['c_index']['robust']['excluded'] = robust_excluded
    q = em.conditional_quantile_days(cif, em.GRID)
    res['days'] = em.days_errors(time[days_mask], event[days_mask], q[days_mask, 1], lo=q[days_mask, 0], hi=q[days_mask, 2])
    res['days_all_animals'] = em.days_errors(time, event, q[:, 1], lo=q[:, 0], hi=q[:, 2])
    res['brier_90_by_group'], res['group_sum_check'] = {}, {}
    for name, groups in groupings.items():
        by = {str(g): {'n': len(idx), 'small_sample': len(idx) < MIN_GROUP_N,
                       'brier': em.brier_cr(time[idx], event[idx], cif[idx, em.H], em.H, G, G_minus)} for g, idx in groups.items()}
        n_total = sum(v['n'] for v in by.values())
        weighted = sum(v['n'] * v['brier'] for v in by.values()) / len(time)
        res['brier_90_by_group'][name] = by
        res['group_sum_check'][name] = {'groups_n': n_total, 'weighted_group_brier': weighted, 'overall_brier': res['brier'][em.H]}
        if n_total != len(time) or abs(weighted - res['brier'][em.H]) > 1e-12:
            raise AssertionError(f'{model}/{name}: group Brier@90 does not add up to the overall value: {res["group_sum_check"][name]}')
    return res


def ipcw_diagnostics(time, event, G, G_minus, caught):
    """Censoring survival at the evaluation days and the largest IPCW weight used at each day."""
    ipcw = {'G': {t: float(G(t)) for t in em.T_EVAL}, 'max_weight': {}, 'G_FLOOR': em.G_FLOOR}
    for t in em.T_EVAL:
        exits = (event != 0) & (time <= t)
        ipcw['max_weight'][t] = float(max(1.0 / np.min(G_minus(time[exits])), 1.0 / G(t)))
    ipcw['floor_triggered'] = any('Censoring survival below' in str(w.message) for w in caught)
    return ipcw


def ipcw_notes(ipcw):
    notes = []
    if ipcw['floor_triggered']:
        notes.append(f'G_FLOOR={em.G_FLOOR} was applied: metrics at t=90 rest on very few animals; state this in the documentation')
    if not 0.3 <= ipcw['G'][em.H] <= 0.7:
        notes.append(f'G(90)={ipcw["G"][em.H]:.3f} is outside the 0.3-0.7 range seen so far; review the censoring estimate')
    return notes


def step8_checks(results):
    """Plausibility checks; thresholds are heuristics, a failed check is a prompt to investigate, not a verdict."""
    checks = []

    def add(name, expected, observed, ok):
        checks.append({'check': name, 'expected': expected, 'observed': observed, 'ok': bool(ok)})

    r = results
    add('null BSS@90 == 0', '0', r['null']['bss'][em.H], abs(r['null']['bss'][em.H]) < 1e-12)
    if 'B0b' in r:
        add('B0b CITL@90 close to +0.09 (drift)', '0.05-0.13', r['B0b']['citl_t90'],
            0.05 <= r['B0b']['citl_t90'] <= 0.13)
    if 'B0b' in r:
        add('B0b BSS@90 > 0', '> 0', r['B0b']['bss'][em.H], r['B0b']['bss'][em.H] > 0)
        add('B0b C-index clearly above 0.5', '> 0.55', r['B0b']['c_index']['all'], r['B0b']['c_index']['all']['c_index'] > 0.55)
    if 'M1' in r:
        if 'B0b' in r:
            add('CS-Cox CITL@90 <= lookup CITL@90', '<= lookup',
                {'CS-Cox': r['M1']['citl_t90'], 'lookup': r['B0b']['citl_t90']},
                r['M1']['citl_t90'] <= r['B0b']['citl_t90'])
        add('M1 mean p_adopt near train level', f'{TRAIN_P_ADOPT_90} +- 0.05', r['M1']['mean_p_adopt_90'],
            abs(r['M1']['mean_p_adopt_90'] - TRAIN_P_ADOPT_90) <= 0.05)
        if 'B0b' in r:
            add('M1 BSS@90 and C-index above B0b', 'both higher',
                {'M1': [r['M1']['bss'][em.H], r['M1']['c_index']['all']['c_index']],
                 'B0b': [r['B0b']['bss'][em.H], r['B0b']['c_index']['all']['c_index']]},
                r['M1']['bss'][em.H] > r['B0b']['bss'][em.H] and
                r['M1']['c_index']['all']['c_index'] > r['B0b']['c_index']['all']['c_index'])
    return checks


def table_markdown(results, ridge=None):
    f = lambda x, d=3: '' if x is None or not np.isfinite(x) else f'{x:.{d}f}'
    lines = ['| Model | Brier@30 | Brier@60 | Brier@90 | BSS@90 | C-index | C-index (robust) | Days n | Days missed | Days MAE | Days MedAE | Signed error | Interval coverage |',
             '|---|---|---|---|---|---|---|---:|---:|---|---|---|---|']
    for m, r in results.items():
        d = r['days']
        lines.append(f"| {m} | {f(r['brier'][30])} | {f(r['brier'][60])} | {f(r['brier'][90])} | {f(r['bss'][90])} | "
                     f"{f(r['c_index']['all']['c_index'])} | {f(r['c_index']['robust']['c_index'])} | "
                     f"{d['n']} | {d.get('n_nan_dropped', 0)} | {f(d['mae'], 2)} | {f(d['medae'], 2)} | "
                     f"{f(d['mean_signed_error'], 2)} | {f(d.get('coverage'))} |")
    if ridge is not None:
        d = ridge['days']
        lines.append(f"| Ridge | — | — | — | — | — | — | {d['n']} | {d.get('n_nan_dropped', 0)} | "
                     f"{f(d['mae'], 2)} | {f(d['medae'], 2)} | "
                     f"{f(d['mean_signed_error'], 2)} | — |")
    return '\n'.join(lines)


def ridge_days_plot(pred_days, actual_days):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    edges = np.histogram_bin_edges(np.concatenate([pred_days, actual_days]), bins='auto')
    ax.hist(pred_days, bins=edges, alpha=.6, label='Ridge predicted', color='#2f6f73')
    ax.hist(actual_days, bins=edges, alpha=.55, label='Actual adoption days', color='#d47a45')
    ax.set_xlabel('Days from intake to adoption')
    ax.set_ylabel('Animals')
    ax.set_title('Ridge predictions vs actual days (90-day complete-follow-up subset)')
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / 'ridge_days_distribution.png', dpi=140)
    plt.close(fig)


def load_days_prediction(filename, val):
    path = PRED / filename
    if not path.exists():
        return None
    frame = pd.read_csv(path)
    if frame.episode_id.duplicated().any() or set(frame.episode_id) != set(val.episode_id):
        raise ValueError(f'{path.name}: episode_id values must match labels_validation.csv exactly')
    aligned = frame.set_index('episode_id').reindex(val.episode_id)
    pred = aligned.pred_days.to_numpy(dtype=float)
    if not np.isfinite(pred).all():
        raise ValueError(f'{path.name}: pred_days must be finite')
    return pred


def ridge_days_diagnostics(val, raw, days_mask, pred_days, complete_pred_days):
    time, event = val.time.to_numpy(), val.event_type.to_numpy()
    eval_mask = days_mask & (event == 1) & (time <= em.H)
    actual = time[eval_mask]
    predicted = pred_days[eval_mask]
    ridge_days_plot(predicted, actual)
    percentiles = {'predicted': np.percentile(predicted, [25, 50, 75]).tolist(),
                   'actual': np.percentile(actual, [25, 50, 75]).tolist()}

    m1_cif = load_cif('M1', None, len(val))
    m1_median = em.conditional_quantile_days(m1_cif, em.GRID)[:, 1] if m1_cif is not None else None
    by_intake = {}
    for intake_type in sorted(raw.intake_type.unique()):
        group_mask = eval_mask & (raw.intake_type.to_numpy() == intake_type)
        n = int(group_mask.sum())
        if n < MIN_GROUP_N:
            continue
        group_result = {'n': n, 'ridge_mean_signed_error': float(np.mean(pred_days[group_mask] - time[group_mask]))}
        if m1_median is not None:
            m1_group_days = em.days_errors(time[group_mask], event[group_mask], m1_median[group_mask])
            group_result['M1_n'] = m1_group_days['n']
            group_result['M1_mean_signed_error'] = m1_group_days['mean_signed_error']
        by_intake[str(intake_type)] = group_result

    full_days = em.days_errors(time[days_mask], event[days_mask], pred_days[days_mask])
    complete_days = (em.days_errors(time[days_mask], event[days_mask], complete_pred_days[days_mask])
                     if complete_pred_days is not None else None)
    return {
        'days': full_days,
        'prediction_summary': {'min': float(pred_days.min()), 'median': float(np.median(pred_days)),
                              'max': float(pred_days.max()), 'over_90': int((pred_days > 90).sum())},
        'evaluation_n': int(eval_mask.sum()),
        'evaluation_percentiles': {'predicted_p25_p50_p75': percentiles['predicted'],
                                   'actual_p25_p50_p75': percentiles['actual']},
        'intake_type_signed_error': by_intake,
        'complete_followup_diagnostic': complete_days,
    }


def representative_cs_cox_examples(cif, val, raw):
    path = PRED / 'M1_validation.csv'
    predictions = pd.read_csv(path)
    if predictions.episode_id.duplicated().any() or set(predictions.episode_id) != set(val.episode_id):
        raise ValueError(f'{path.name}: episode_id values must match labels_validation.csv exactly')
    predictions = predictions.set_index('episode_id').reindex(val.episode_id)
    probabilities = predictions.p_adopt.to_numpy(dtype=float)
    if not np.isfinite(probabilities).all() or not np.allclose(probabilities, cif[:, em.H]):
        raise ValueError(f'{path.name}: p_adopt does not match M1_cif1.npy')

    quantiles = em.conditional_quantile_days(cif, em.GRID)
    rows, selected = [], []
    for name, quantile in (('Low', .1), ('Medium', .5), ('High', .9)):
        target = float(np.quantile(probabilities, quantile))
        index = int(np.argmin(np.abs(probabilities - target)))
        selected.append((name, index))
        item = raw.iloc[index]
        rows.append({
            'case': name,
            'probability_quantile': quantile,
            'episode_id': val.episode_id.iloc[index],
            'species': item.species,
            'intake_type': item.intake_type,
            'sex_at_intake': item.sex_at_intake,
            'age_days_approx': item.age_days_approx,
            'intake_condition': item.intake_condition,
            'p_adopt_90': probabilities[index],
            'days_q25': quantiles[index, 0],
            'days_q50': quantiles[index, 1],
            'days_q75': quantiles[index, 2],
            'p_still_30': predictions.p_still_30.iloc[index],
        })
    examples = pd.DataFrame(rows)
    examples.to_csv(OUT / 'cs_cox_representative_animals.csv', index=False)

    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), sharex=True, sharey=True)
    for ax, row, (name, index) in zip(axes, rows, selected):
        ax.plot(em.GRID, cif[index], color='#26728a', lw=2)
        ax.scatter([em.H], [row['p_adopt_90']], color='#d46a43', zorder=3, label='P_adopt@90')
        median = row['days_q50']
        if np.isfinite(median):
            ax.axvline(median, color='#4d7f58', linestyle='--', lw=1.2, label=f'q50 = {median:.0f}d')
        else:
            ax.text(.04, .94, 'Days not shown (P < 0.1)', transform=ax.transAxes, va='top', fontsize=8)
        ax.set_title(f'{name} P_adopt={row["p_adopt_90"]:.3f}')
        ax.set_xlim(0, em.H)
        ax.set_ylim(0, 1)
        ax.set_xlabel('Days from intake')
        ax.grid(alpha=.2)
        ax.legend(fontsize=8, loc='lower right')
    axes[0].set_ylabel('Cumulative adoption probability')
    fig.suptitle('CS-Cox validation examples selected near P_adopt p10 / p50 / p90')
    fig.tight_layout()
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / 'cs_cox_representative_curves.svg', format='svg')
    plt.close(fig)
    return examples


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    load_config(parser.parse_args(argv).config)
    FIG.mkdir(parents=True, exist_ok=True)
    _, train, _ = load_split('train')
    _, val, raw = load_split('validation')
    time, event = val.time.to_numpy(), val.event_type.to_numpy()
    sex_unknown = raw['sex_unknown'].astype(bool).to_numpy()
    age_values = raw['age_days_approx']
    age_missing = age_values.isna().to_numpy() | age_values.astype('string').eq('__MISSING__').fillna(False).to_numpy()
    robust_mask = ~sex_unknown & ~age_missing
    robust_excluded = {'sex_unknown': int(sex_unknown.sum()), 'age_missing': int(age_missing.sum()),
                       'both': int((sex_unknown & age_missing).sum()),
                       'total_excluded': int((~robust_mask).sum())}
    robust_n_events = int(((event == 1) & robust_mask).sum())
    print(f"robust C-index excludes {robust_excluded['sex_unknown']} sex-Unknown, "
          f"{robust_excluded['age_missing']} age-missing ({robust_excluded['both']} both); "
          f"keeps {int(robust_mask.sum())} animals, including {robust_n_events} adoptions")
    days_mask = (pd.to_datetime(val.prediction_time, utc=True) <= DAYS_ADMITTED_ON_OR_BEFORE).to_numpy()
    print(f'days metrics use {int(days_mask.sum())} of {len(val)} validation animals admitted on or before '
          f'{DAYS_ADMITTED_ON_OR_BEFORE.tz_convert("America/Chicago")}')
    G, G_minus = em.censoring_km(time, event)  # censoring distribution estimated on validation itself
    groupings = {name: {g: np.flatnonzero((raw[name] == g).to_numpy()) for g in sorted(raw[name].unique())} for name in GROUPINGS}
    null_cif = load_cif('null', train, len(val))
    results, skipped = {}, []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        ipcw = ipcw_diagnostics(time, event, G, G_minus, caught)
        null_brier = {t: em.brier_cr(time, event, null_cif[:, t], t, G, G_minus) for t in em.T_EVAL}
        for model in MODELS:
            cif = null_cif if model == 'null' else load_cif(model, train, len(val))
            if cif is None:
                skipped.append(model)
                continue
            results[model] = evaluate(model, cif, val, train, G, G_minus, null_brier, groupings, days_mask,
                                      robust_mask, robust_excluded)
        ipcw['floor_triggered'] = any('Censoring survival below' in str(w.message) for w in caught)
    for w in caught:
        warnings.warn_explicit(w.message, w.category, w.filename, w.lineno)
    ridge_pred = load_days_prediction('ridge_validation.csv', val)
    ridge_complete_pred = load_days_prediction('ridge_complete_followup_validation.csv', val)
    ridge_result = (ridge_days_diagnostics(val, raw, days_mask, ridge_pred, ridge_complete_pred)
                    if ridge_pred is not None else None)
    cs_cox_examples = (representative_cs_cox_examples(load_cif('M1', train, len(val)), val, raw)
                       if 'M1' in results else None)
    checks = step8_checks(results)
    notes = ipcw_notes(ipcw) + [f'check failed: {c["check"]} (expected {c["expected"]}, observed {c["observed"]})' for c in checks if not c['ok']]
    out = {'config': {'H': em.H, 'T_EVAL': em.T_EVAL, 'MIN_P': em.MIN_P, 'G_FLOOR': em.G_FLOOR, 'MIN_BIN_N': em.MIN_BIN_N,
                      'min_group_n': MIN_GROUP_N, 'split': 'validation', 'n': len(val),
                      'days_eval_admitted_on_or_before': str(DAYS_ADMITTED_ON_OR_BEFORE), 'days_eval_n_animals': int(days_mask.sum())},
           'ipcw': ipcw, 'models': results, 'checks': checks, 'skipped_models': skipped, 'sanity_notes': notes}
    if ridge_result is not None:
        out['ridge_days'] = ridge_result
    if cs_cox_examples is not None:
        out['cs_cox_representative_examples'] = cs_cox_examples.to_dict('records')
    (OUT / 'metrics_validation.json').write_text(json.dumps(clean(out), indent=2))
    table = table_markdown(results, ridge_result)
    (OUT / 'metrics_validation_table.md').write_text(table + '\n')
    print(table)
    print('IPCW: G =', {t: round(v, 4) for t, v in ipcw['G'].items()}, '| max weight =',
          {t: round(v, 2) for t, v in ipcw['max_weight'].items()}, '| floor triggered:', ipcw['floor_triggered'])
    for c in checks:
        print(('PASS ' if c['ok'] else 'CHECK'), c['check'], '| expected', c['expected'], '| observed', c['observed'])
    print('skipped (no prediction file):', skipped)
    if skipped:
        raise SystemExit(f'missing prediction files for {skipped}; run scripts/train_baselines.py first')

if __name__ == '__main__':
    main()
