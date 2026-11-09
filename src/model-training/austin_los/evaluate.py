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


def _landmark_metrics(cif_adopt, cif_other, null_adopt, null_other, split, train, d, h):
    keep, lm = landmark_subset(split.labels, d)
    _, train_lm = landmark_subset(train.labels, d)
    time, event = lm.time.to_numpy(float), lm.event_type.to_numpy(int)
    G, G_minus = em.censoring_km(time, event)
    n = int(keep.sum())
    p = product_outputs(cif_adopt[keep], cif_other[keep], np.full(n, d), h=h).p_adopt_next30.to_numpy(float)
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


def evaluate_detailed(model, split, train, horizon_days=30, landmarks=(0, 30), rmst_tau=180):
    """Return (metrics, extras); extras holds curves and the t=H calibration table for plotting."""
    grid_max = max(em.H, rmst_tau)
    cif_adopt, cif_other, surv = model.predict_curves(split, grid=np.arange(grid_max + 1))
    cif_adopt_h, cif_other_h = cif_adopt[:, :em.H + 1], cif_other[:, :em.H + 1]
    null = em.aalen_johansen_cif(train.labels.time, train.labels.event_type, em.GRID)
    null_adopt, null_other = (np.tile(c, (len(split), 1)) for c in null[:2])
    time, event = split.labels.time.to_numpy(float), split.labels.event_type.to_numpy(int)
    train_time, train_event = train.labels.time.to_numpy(float), train.labels.event_type.to_numpy(int)
    m = {'n': len(split), 'n_adopt': int((event == 1).sum())}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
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
        h = horizon_days
        m[f'auc_at_{h}d'] = auc_adopt(time, event, cif_adopt[:, h], h, G, G_minus)
        observed = event != 0
        m[f'rmst_mae_{rmst_tau}'] = float(np.mean(np.abs(rmst(surv[observed], rmst_tau)
                                                         - np.minimum(time[observed], rmst_tau))))
        m[f'rmst_n_{rmst_tau}'] = int(observed.sum())
        for d in landmarks:
            m.update(_landmark_metrics(cif_adopt_h, cif_other_h, null_adopt, null_other, split, train, int(d), h))
    m['ipcw_floor_triggered'] = any('Censoring survival below' in str(w.message) for w in caught)
    # Metrics that are undefined for this model/split (NaN, e.g. AUC with no cases) are omitted, never faked.
    metrics = {k: float(v) for k, v in m.items() if np.isfinite(float(v))}
    extras = {'cif_adopt': cif_adopt_h, 'cif_other': cif_other_h, 'calibration_90': table,
              'observed': em.aalen_johansen_cif(time, event, em.GRID)}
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
