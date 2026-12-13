"""Flat metric dict for one model on one split (validation or, explicitly, test).

Unconditional metrics score the curves from intake (as run_eval.py does); d{d}/ metrics are landmark versions
(as run_landmark_eval.py does): only animals still in the shelter after d days, scoring the conditional
adoption probability over the next `horizon_days`. The censoring distribution G is estimated on the scored
split itself; the null reference is the train Aalen-Johansen curve (= km_baseline).
"""
import warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from los_cox import eval_metrics as em
from los_cox.product_outputs import product_outputs
from los_cox.scripts.run_landmark_eval import landmark_subset


def robust_mask(raw):
    """Same rule as run_eval.main: drop sex-Unknown and age-missing animals."""
    sex_unknown = raw['sex_unknown'].astype(bool).to_numpy()
    age = raw['age_days_approx']
    age_missing = age.isna().to_numpy() | age.astype('string').eq('__MISSING__').fillna(False).to_numpy()
    return ~sex_unknown & ~age_missing


def auc_adopt(time, event, pred, t, G, G_minus):
    """IPCW cumulative/dynamic AUC for adoption by day t; other exits by t and animals still in care are controls,
    animals censored before t are dropped (their weight is carried by the IPCW weights)."""
    time, event, pred = np.asarray(time, float), np.asarray(event, int), np.asarray(pred, float)
    done = time <= t
    case = done & (event == 1)
    control = (done & (event == 2)) | ~done
    weight = np.zeros(len(time))
    exited = done & (event != 0)
    weight[exited] = 1.0 / G_minus(time[exited])
    weight[~done] = 1.0 / G(t)
    keep = case | control
    if case[keep].all() or not case[keep].any():
        return float('nan')
    return float(roc_auc_score(case[keep], pred[keep], sample_weight=weight[keep]))


def rmst(surv, tau):
    """Restricted mean of the stay up to tau days from survival curves on the daily grid 0..>=tau (trapezoid)."""
    return np.trapezoid(surv[:, :tau + 1], dx=1.0, axis=1)


def p_adopt_within(model, split, d, h, curves=None):
    """P(adopted in (d, d+h] | in care at day d) for every row of `split` (rows not at risk are scored too;
    callers mask them). Uses model.predict_adopt_prob when the model has it; otherwise
    (CIF_adopt(d+h) - CIF_adopt(d)) / S(d) from the curves, exactly as product_outputs computes it."""
    if hasattr(model, 'predict_adopt_prob'):
        return np.asarray(model.predict_adopt_prob(split, d, h), dtype=float)
    cif_adopt, cif_other = curves if curves is not None else model.predict_curves(split)[:2]
    return product_outputs(cif_adopt, cif_other, np.full(len(split), d), h=h).p_adopt_next30.to_numpy(float)


def _landmark_metrics(p_all, null_adopt, null_other, split, train, d, h):
    """IPCW metrics at landmark d on all animals in care at d (window-censored rows get weight 0)."""
    keep, lm = landmark_subset(split.labels, d)
    _, train_lm = landmark_subset(train.labels, d)
    time, event = lm.time.to_numpy(float), lm.event_type.to_numpy(int)
    G, G_minus = em.censoring_km(time, event)
    n = int(keep.sum())
    p = p_all[keep]
    p_null = product_outputs(null_adopt[keep], null_other[keep], np.full(n, d), h=h).p_adopt_next30.to_numpy(float)
    brier = em.brier_cr(time, event, p, h, G, G_minus)
    brier_null = em.brier_cr(time, event, p_null, h, G, G_minus)
    observed = em.aalen_johansen_cif(time, event, [h])[0][0]
    c = em.c_index_ipcw(time, event == 1, p, train_lm.time.to_numpy(float),
                        train_lm.event_type.to_numpy(int) == 1, tau=h)['c_index']
    k = f'd{d}/'
    return {f'{k}n': n, f'{k}n_adopt_{h}d': int(((event == 1) & (time <= h)).sum()),
            f'{k}brier_adopt_{h}d': brier, f'{k}bss_adopt_{h}d': em.brier_skill(brier, brier_null),
            f'{k}c_index_adopt_{h}d': c, f'{k}citl_adopt_{h}d': float(p.mean() - observed),
            f'{k}auc_adopt_{h}d': auc_adopt(time, event, p, h, G, G_minus)}


def landmark_calibration(p_all, split, d, h, n_bins=10):
    """Compare predictions with each bin's AJ adoption CIF among all animals at risk at d.

    Window-censored animals stay in the risk sets. Dropping them would estimate a complete-case
    proportion, inconsistent with the censoring-aware CITL and Brier metrics in this report.
    Small bins and bins whose follow-up does not support the horizon are flagged, not hidden.
    """
    if h <= 0 or d < 0 or n_bins < 1:
        raise ValueError('require d >= 0, h > 0, and n_bins >= 1')
    p_all = np.asarray(p_all, dtype=float)
    if p_all.shape != (len(split),):
        raise ValueError('predictions must have one value per split row')
    keep, lm = landmark_subset(split.labels, d)
    p = p_all[keep]
    if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError('at-risk predictions must be finite probabilities in [0, 1]')
    columns = ['mean_pred', 'observed', 'n', 'n_window_censored', 'horizon_supported', 'unreliable']
    if not len(lm):
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame({'p': p, 'time': lm.time.to_numpy(float),
                          'event': lm.event_type.to_numpy(int)})
    frame['bin'] = pd.qcut(frame.p, n_bins, duplicates='drop') if frame.p.nunique() > 1 else 'all'
    rows = []
    for _, group in frame.groupby('bin', observed=True):
        adopt, _, survival = em.aalen_johansen_cif(group.time, group.event, [h])
        supported = bool((group.time >= h).any() or survival[0] == 0)
        rows.append({'mean_pred': float(group.p.mean()), 'observed': float(adopt[0]),
                     'n': len(group),
                     'n_window_censored': int(((group.event == 0) & (group.time <= h)).sum()),
                     'horizon_supported': supported,
                     'unreliable': len(group) < em.MIN_BIN_N or not supported})
    return pd.DataFrame(rows, columns=columns)


def km_rmst(time, event, tau):
    """Censoring-aware restricted mean stay: area under the Kaplan-Meier curve of any exit, 0..tau (daily grid)."""
    surv = em.aalen_johansen_cif(time, event, np.arange(tau + 1))[2]
    return float(rmst(surv[None, :], tau)[0])


def rmst_calibration(pred, time, event, tau, n_bins=10):
    """Deciles of predicted RMST vs the Kaplan-Meier RMST of the animals in each decile."""
    frame = pd.DataFrame({'pred': pred, 'time': time, 'event': event})
    frame['bin'] = pd.qcut(frame.pred, n_bins, duplicates='drop') if frame.pred.nunique() > 1 else 'all'
    rows = [{'mean_pred_rmst': float(g.pred.mean()), 'km_rmst': km_rmst(g.time, g.event, tau), 'n': len(g)}
            for _, g in frame.groupby('bin', observed=True)]
    return pd.DataFrame(rows)


def evaluate_detailed(model, split, train, horizon_days=30, landmarks=(0, 30), rmst_tau=180):
    """Return (metrics, extras). Landmark metrics (d{d}/) are computed for every model from p_adopt_within;
    curve metrics from intake only for models with curves (lgbm has none, so those keys are not logged)."""
    h = horizon_days
    null = em.aalen_johansen_cif(train.labels.time, train.labels.event_type, em.GRID)
    null_adopt, null_other = (np.tile(c, (len(split), 1)) for c in null[:2])
    time, event = split.labels.time.to_numpy(float), split.labels.event_type.to_numpy(int)
    train_time, train_event = train.labels.time.to_numpy(float), train.labels.event_type.to_numpy(int)
    m = {'n': len(split), 'n_adopt': int((event == 1).sum())}
    extras = {'observed': em.aalen_johansen_cif(time, event, em.GRID), 'landmark_calibration': {}}
    curves = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        if model.provides_curves:
            grid_max = max(em.H, rmst_tau + max([int(d) for d in landmarks] + [0]))
            cif_adopt, cif_other, surv = model.predict_curves(split, grid=np.arange(grid_max + 1))
            curves = (cif_adopt[:, :em.H + 1], cif_other[:, :em.H + 1])
            G, G_minus = em.censoring_km(time, event)
            for t in em.T_EVAL:
                m[f'brier_{t}'] = em.brier_cr(time, event, cif_adopt[:, t], t, G, G_minus)
                m[f'bss_{t}'] = em.brier_skill(m[f'brier_{t}'], em.brier_cr(time, event, null_adopt[:, t], t, G, G_minus))
            briers = [em.brier_cr(time, event, cif_adopt[:, t], t, G, G_minus) for t in em.GRID]
            m['ibs_adopt_0_90'] = float(np.trapezoid(briers, em.GRID) / em.H)
            table, m['citl_90'] = em.calibration_table(time, event, cif_adopt[:, em.H], em.H)
            m['mean_p_adopt_90'] = float(cif_adopt[:, em.H].mean())
            m['c_index'] = em.c_index_adopt(time, event, cif_adopt[:, em.H], train_time, train_event, tau=em.H)['c_index']
            m['c_index_robust'] = em.c_index_adopt(time, event, cif_adopt[:, em.H], train_time, train_event, tau=em.H,
                                                   mask=robust_mask(split.raw))['c_index']
            m[f'auc_at_{h}d'] = auc_adopt(time, event, cif_adopt[:, h], h, G, G_minus)
            observed = event != 0
            m[f'rmst_mae_{rmst_tau}'] = float(np.mean(np.abs(rmst(surv[observed], rmst_tau)
                                                             - np.minimum(time[observed], rmst_tau))))
            m[f'rmst_n_{rmst_tau}'] = int(observed.sum())
            # Censoring-aware LOS calibration: unlike rmst_mae_*, every animal counts (censored ones via KM).
            pred_rmst = rmst(surv, rmst_tau)
            m[f'rmst_calib_bias_{rmst_tau}'] = float(pred_rmst.mean() - km_rmst(time, event, rmst_tau))
            m[f'mean_pred_rmst_{rmst_tau}'] = float(pred_rmst.mean())
            extras['rmst_calibration'] = {0: rmst_calibration(pred_rmst, time, event, rmst_tau)}
            for d in (int(d) for d in landmarks if int(d) > 0):
                keep, lm = landmark_subset(split.labels, d)
                cond = surv[keep, d:d + rmst_tau + 1] / np.maximum(surv[keep, d], 1e-12)[:, None]
                pred_cond = rmst(cond, rmst_tau)
                lt, le = lm.time.to_numpy(float), lm.event_type.to_numpy(int)
                m[f'd{d}/rmst_calib_bias_{rmst_tau}'] = float(pred_cond.mean() - km_rmst(lt, le, rmst_tau))
                m[f'd{d}/mean_pred_rmst_{rmst_tau}'] = float(pred_cond.mean())
                extras['rmst_calibration'][d] = rmst_calibration(pred_cond, lt, le, rmst_tau)
            extras.update(cif_adopt=curves[0], cif_other=curves[1], calibration_90=table)
        for d in landmarks:
            p_all = p_adopt_within(model, split, int(d), h, curves=curves)
            m.update(_landmark_metrics(p_all, null_adopt, null_other, split, train, int(d), h))
            extras['landmark_calibration'][int(d)] = landmark_calibration(p_all, split, int(d), h)
    m['ipcw_floor_triggered'] = any('Censoring survival below' in str(w.message) for w in caught)
    # Metrics that are undefined for this model/split (NaN, e.g. AUC with no cases) are omitted, never faked.
    metrics = {k: float(v) for k, v in m.items() if np.isfinite(float(v))}
    return metrics, extras


def evaluate(model, split, train, horizon_days=30, landmarks=(0, 30), rmst_tau=180):
    """Flat {name: float} metrics; see module docstring."""
    return evaluate_detailed(model, split, train, horizon_days, landmarks, rmst_tau)[0]


def curves_figure(extras, title):
    """Mean predicted CIFs vs the Aalen-Johansen estimate on the scored split."""
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    obs_adopt, obs_other, _ = extras['observed']
    ax.step(em.GRID, obs_adopt, where='post', color='C0', label='observed adoption (AJ)')
    ax.step(em.GRID, obs_other, where='post', color='C1', label='observed other exit (AJ)')
    ax.plot(em.GRID, extras['cif_adopt'].mean(0), '--', color='C0', label='mean predicted adoption CIF')
    ax.plot(em.GRID, extras['cif_other'].mean(0), '--', color='C1', label='mean predicted other-exit CIF')
    ax.set_xlabel('days since intake'); ax.set_ylabel('cumulative incidence'); ax.set_title(title)
    ax.legend(fontsize=8); fig.tight_layout()
    return fig


def calibration_figure(extras, title):
    table = extras['calibration_90']
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], 'k--', lw=.8)
    ok = ~table.unreliable
    ax.scatter(table.mean_pred[ok], table.observed[ok], s=table.n[ok] / 4, alpha=.7, label='bin (size ~ n)')
    ax.scatter(table.mean_pred[~ok], table.observed[~ok], s=table.n[~ok] / 4, facecolors='none', edgecolors='r',
               label=f'unreliable (n<{em.MIN_BIN_N})')
    lim = max(table.mean_pred.max(), table.observed.max(), .1) * 1.1
    ax.set_xlim(0, lim); ax.set_ylim(0, lim)
    ax.set_xlabel('mean predicted CIF_adopt(90)'); ax.set_ylabel('observed (AJ) CIF_adopt(90)')
    ax.set_title(title); ax.legend(fontsize=8); fig.tight_layout()
    return fig


def landmark_calibration_figure(table, d, h, title):
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], 'k--', lw=.8)
    if not table.empty:
        ok = ~table.unreliable.astype(bool)
        ax.scatter(table.loc[ok, 'mean_pred'], table.loc[ok, 'observed'], label='AJ estimate')
        ax.scatter(table.loc[~ok, 'mean_pred'], table.loc[~ok, 'observed'],
                   facecolors='none', edgecolors='r', label='small bin / limited follow-up')
        ax.legend(fontsize=8)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.set_xlabel(f'mean predicted P(adopt in (d, d+{h}] | in care at d)')
    ax.set_ylabel('observed adoption probability (Aalen–Johansen)')
    ax.set_title(f'{title}, d={d} (all at-risk animals; censoring-aware)', fontsize=9); fig.tight_layout()
    return fig


def rmst_calibration_figure(table, d, tau, title):
    fig, ax = plt.subplots(figsize=(5, 5))
    lim = max(table.mean_pred_rmst.max(), table.km_rmst.max()) * 1.1
    ax.plot([0, lim], [0, lim], 'k--', lw=.8)
    ax.plot(table.mean_pred_rmst, table.km_rmst, 'o-', ms=4)
    ax.set_xlim(0, lim); ax.set_ylim(0, lim)
    what = 'restricted mean stay' if d == 0 else f'restricted mean remaining stay after day {d}'
    ax.set_xlabel(f'mean predicted {what} (tau={tau})', fontsize=8); ax.set_ylabel('Kaplan-Meier RMST in decile')
    ax.set_title(f'{title}: RMST calibration, d={d} (deciles of prediction)', fontsize=9); fig.tight_layout()
    return fig
