"""Validation metrics for competing-risks baselines (adoption CIF). The test split is never used here.

Conventions: time in days (> 0); event 0 = censored, 1 = adoption, 2 = other exit; an animal is
"done by t" when time <= t; at tied times events come before censoring.
"""
import warnings
import numpy as np
import pandas as pd

H = 90
T_EVAL = [30, 60, 90]
MIN_P = 0.1          # below this adoption probability no days are predicted
G_FLOOR = 0.05       # minimum value of the censoring survival function
MIN_BIN_N = 30       # calibration bins smaller than this are flagged unreliable
GRID = np.arange(0, H + 1)


def _arrays(time, event):
    time, event = np.asarray(time, dtype=float), np.asarray(event, dtype=int)
    if time.shape != event.shape or time.ndim != 1 or len(time) == 0:
        raise ValueError('time and event must be non-empty 1-D arrays of equal length')
    return time, event


def _eval_step(times, values, x, before_first):
    pos = np.searchsorted(times, x, side='right') - 1
    return np.where(pos >= 0, values[np.clip(pos, 0, None)], before_first)


def aalen_johansen_cif(time, event, grid):
    """Aalen-Johansen estimator without tie jitter. Returns (cif1, cif2, surv) on `grid`."""
    time, event = _arrays(time, event)
    grid = np.asarray(grid, dtype=float)
    order = np.argsort(time, kind='stable')
    t, e = time[order], event[order]
    times, first, _ = np.unique(t, return_index=True, return_counts=True)
    at_risk = (len(t) - first).astype(float)
    d1 = np.add.reduceat((e == 1).astype(float), first)
    d2 = np.add.reduceat((e == 2).astype(float), first)
    surv = np.cumprod(1.0 - (d1 + d2) / at_risk)
    surv_prev = np.concatenate([[1.0], surv[:-1]])
    cif1 = np.cumsum(surv_prev * d1 / at_risk)
    cif2 = np.cumsum(surv_prev * d2 / at_risk)
    return (_eval_step(times, cif1, grid, 0.0), _eval_step(times, cif2, grid, 0.0),
            _eval_step(times, surv, grid, 1.0))


def _floored(values):
    values = np.asarray(values, dtype=float)
    if np.any(values < G_FLOOR):
        warnings.warn(f'Censoring survival below {G_FLOOR}; clipped to {G_FLOOR}', stacklevel=3)
    out = np.maximum(values, G_FLOOR)
    return out if out.ndim else float(out)


def censoring_km(time, event):
    """Kaplan-Meier of the censoring time. Returns callables (G, G_minus) = (P(C>t), P(C>=t)).

    Animals that truly left (event 1 or 2) at a tied time are removed from the risk set
    before the censorings at that time are counted.
    """
    time, event = _arrays(time, event)
    order = np.argsort(time, kind='stable')
    t, e = time[order], event[order]
    times, first, _ = np.unique(t, return_index=True, return_counts=True)
    at_risk = (len(t) - first).astype(float)
    exits = np.add.reduceat((e != 0).astype(float), first)
    cens = np.add.reduceat((e == 0).astype(float), first)
    risk_after_exits = at_risk - exits
    factor = np.where(cens > 0, 1.0 - cens / np.maximum(risk_after_exits, 1.0), 1.0)
    values = np.cumprod(factor)

    def G(x):
        return _floored(_eval_step(times, values, np.asarray(x, dtype=float), 1.0))

    def G_minus(x):
        pos = np.searchsorted(times, np.asarray(x, dtype=float), side='left') - 1
        return _floored(np.where(pos >= 0, values[np.clip(pos, 0, None)], 1.0))

    return G, G_minus


def brier_cr(time, event, pred_t, t, G, G_minus):
    """IPCW Brier score of the adoption CIF at day t, averaged over all n animals."""
    time, event = _arrays(time, event)
    pred = np.asarray(pred_t, dtype=float)
    done = time <= t
    adopted, other, alive = done & (event == 1), done & (event == 2), ~done
    weight, loss = np.zeros(len(time)), np.zeros(len(time))
    exited = adopted | other
    weight[exited] = 1.0 / G_minus(time[exited])
    weight[alive] = 1.0 / G(t)
    loss[adopted] = (1.0 - pred[adopted]) ** 2
    loss[other | alive] = pred[other | alive] ** 2
    return float(np.sum(weight * loss) / len(time))


def brier_still(time, event, pred_t, t, G, G_minus):
    """IPCW Brier score for still being in shelter at t; either exit cause is a non-stay."""
    time, event = _arrays(time, event)
    pred = np.asarray(pred_t, dtype=float)
    if pred.shape != time.shape:
        raise ValueError('pred_t must match time and event')
    exits = (event != 0) & (time <= t)
    still = ~exits & (time >= t)
    censored_before = (event == 0) & (time < t)
    weight = np.zeros(len(time))
    loss = np.zeros(len(time))
    weight[exits] = 1.0 / G_minus(time[exits])
    weight[still & (time > t)] = 1.0 / G(t)
    weight[still & (time == t)] = 1.0 / G_minus(t)
    loss[exits] = pred[exits] ** 2
    loss[still] = (1.0 - pred[still]) ** 2
    weight[censored_before] = 0.0
    return float(np.sum(weight * loss) / len(time))


def brier_skill(bs_model, bs_null):
    return 1.0 - bs_model / bs_null


def calibration_table(time, event, pred_t, t, n_bins=10):
    """Quantile-binned calibration of CIF1(t). Returns (table, citl) with citl = mean(pred) - AJ CIF1(t)."""
    time, event = _arrays(time, event)
    pred = np.asarray(pred_t, dtype=float)
    frame = pd.DataFrame({'time': time, 'event': event, 'pred': pred})
    frame['bin'] = pd.qcut(frame.pred, n_bins, duplicates='drop') if frame.pred.nunique() > 1 else 'all'
    rows = []
    for label, g in frame.groupby('bin', observed=True):
        observed = float(aalen_johansen_cif(g.time, g.event, [t])[0][0])
        rows.append({'bin': str(label), 'n': len(g), 'mean_pred': float(g.pred.mean()), 'observed': observed,
                     'diff': float(g.pred.mean()) - observed, 'unreliable': len(g) < MIN_BIN_N})
    citl = float(pred.mean() - aalen_johansen_cif(time, event, [t])[0][0])
    return pd.DataFrame(rows), citl


def c_index_adopt(time, event, risk, train_time, train_event, tau=H, mask=None):
    """IPCW C-index for adoption (event == 1) up to `tau`.

    Cause-specific approximation: other exits and censoring are both treated as censored, so
    the censoring distribution estimated by scikit-survival also absorbs competing exits.
    """
    return c_index_ipcw(time, np.asarray(event) == 1, risk, train_time,
                        np.asarray(train_event) == 1, tau=tau, mask=mask)


def c_index_ipcw(time, event, risk, train_time, train_event, tau=H, mask=None):
    """Generic IPCW C-index for an event indicator, with censoring estimated from training labels."""
    from sksurv.metrics import concordance_index_ipcw
    from sksurv.util import Surv
    train_time, train_event = np.asarray(train_time, dtype=float), np.asarray(train_event, dtype=bool)
    time, event, risk = np.asarray(time, dtype=float), np.asarray(event, dtype=bool), np.asarray(risk, dtype=float)
    if not (time.shape == event.shape == risk.shape):
        raise ValueError('time, event, and risk must have matching shapes')
    if mask is not None:
        mask = np.asarray(mask, dtype=bool)
        if mask.shape != time.shape:
            raise ValueError('mask must have the same shape as validation arrays')
        time, event, risk = time[mask], event[mask], risk[mask]
    if len(time) == 0:
        raise ValueError('C-index mask selected no validation rows')
    y_train = Surv.from_arrays(event=train_event, time=train_time)
    y_test = Surv.from_arrays(event=event, time=time)
    score, concordant, discordant, tied_risk, _ = concordance_index_ipcw(y_train, y_test, risk, tau=tau)
    comparable = concordant + discordant + tied_risk
    return {'c_index': float(score), 'n_used': int(len(time)), 'n_events': int((event & (time <= tau)).sum()),
            'n_concordant': float(concordant), 'n_discordant': float(discordant), 'n_tied_risk': float(tied_risk),
            'tied_risk_share': float(tied_risk / comparable) if comparable else 0.0}


def conditional_quantile_days(cif, grid=GRID, H=H, qs=(0.25, 0.5, 0.75), min_p=MIN_P):
    """Day by which a fraction q of the animal's adoption probability by day H has accumulated; NaN if p < min_p."""
    cif, grid = np.asarray(cif, dtype=float), np.asarray(grid)
    upto = grid <= H
    window, days = cif[:, upto], grid[upto]
    p = window[:, -1]
    out = np.full((len(cif), len(qs)), np.nan)
    for j, q in enumerate(qs):
        reached = window >= q * p[:, None] - 1e-9
        out[:, j] = days[np.argmax(reached, axis=1)]
    out[p < min_p] = np.nan
    return out


def days_errors(time, event, pred_days, lo=None, hi=None, H=H):
    """Error of predicted days among animals adopted within H days; signed error = predicted - actual."""
    time, event = _arrays(time, event)
    keep = (event == 1) & (time <= H)
    actual, pred = time[keep], np.asarray(pred_days, dtype=float)[keep]
    valid = ~np.isnan(pred)
    result = {'n': int(valid.sum()), 'n_nan_dropped': int((~valid).sum())}
    err = pred[valid] - actual[valid]
    result.update(mae=float(np.mean(np.abs(err))) if err.size else np.nan,
                  medae=float(np.median(np.abs(err))) if err.size else np.nan,
                  mean_signed_error=float(np.mean(err)) if err.size else np.nan)
    if lo is not None and hi is not None:
        lo_k, hi_k = np.asarray(lo, dtype=float)[keep][valid], np.asarray(hi, dtype=float)[keep][valid]
        result['coverage'] = float(np.mean((lo_k <= actual[valid]) & (actual[valid] <= hi_k))) if err.size else np.nan
    return result
