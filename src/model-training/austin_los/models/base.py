"""Shared interface and helpers for competing-risks curve models (all curves on the daily grid t = 0..90)."""
from abc import ABC, abstractmethod
import numpy as np
import pandas as pd
from los_cox import eval_metrics as em

H = em.H


class CurveModel(ABC):
    @abstractmethod
    def fit(self, X, labels, raw):
        """Fit on train only."""

    @abstractmethod
    def predict_curves(self, X, raw):
        """Return (cif1, cif2, surv), each (n, 91)."""


def combine_cause_specific(L1, L2):
    """Turn cause-specific cumulative hazards (n, 91) into (cif1, cif2, surv).

    S(t) = exp(-(L1 + L2)). Within each day the hazards are treated as constant, so the day's exit probability
    S(t-1) * (1 - exp(-dL)) is split between causes in proportion dL_k / dL. The plain left-endpoint sum
    S(t-1) * dL_k exceeds 1 when a day's cumulative-hazard increment is large (e.g. unknown-sex animals).
    """
    L1, L2 = np.array(L1, dtype=float), np.array(L2, dtype=float)
    L1[:, 0] = 0.0
    L2[:, 0] = 0.0
    dL1, dL2 = np.diff(L1, axis=1, prepend=0), np.diff(L2, axis=1, prepend=0)
    dL = dL1 + dL2
    surv = np.exp(-(L1 + L2))
    surv_prev = np.concatenate([np.ones((len(surv), 1)), surv[:, :-1]], axis=1)
    exit_prob = surv_prev * -np.expm1(-dL)
    share1 = np.divide(dL1, dL, out=np.zeros_like(dL), where=dL > 0)
    return np.cumsum(exit_prob * share1, axis=1), np.cumsum(exit_prob * (1 - share1) * (dL > 0), axis=1), surv


def curves_to_outputs(episode_id, cif1, surv):
    q = em.conditional_quantile_days(cif1, em.GRID)
    return pd.DataFrame({'episode_id': np.asarray(episode_id), 'p_adopt': cif1[:, H],
                         'days_q25': q[:, 0], 'days_q50': q[:, 1], 'days_q75': q[:, 2], 'p_still_30': surv[:, 30]})


def self_check(cif1, cif2, surv, tol_sum, name=''):
    """Raise if the curves are not valid probabilities; returns summary of p_adopt."""
    for label, arr in (('cif1', cif1), ('cif2', cif2), ('surv', surv)):
        if arr.shape[1] != len(em.GRID) or not np.isfinite(arr).all():
            raise ValueError(f'{name}: {label} has wrong shape or non-finite values')
        if arr.min() < -1e-9 or arr.max() > 1 + 1e-9:
            raise ValueError(f'{name}: {label} outside [0, 1]')
    for label, arr in (('cif1', cif1), ('cif2', cif2)):
        if (np.diff(arr, axis=1) < -1e-9).any():
            raise ValueError(f'{name}: {label} decreases in t')
    gap = float(np.abs(cif1 + cif2 + surv - 1).max())
    if gap >= tol_sum:
        raise ValueError(f'{name}: max |cif1 + cif2 + surv - 1| = {gap:.3g} exceeds {tol_sum}')
    p = cif1[:, H]
    summary = {'mean': float(p.mean()), 'p10': float(np.quantile(p, .1)), 'p50': float(np.quantile(p, .5)),
               'p90': float(np.quantile(p, .9)), 'max_sum_gap': gap}
    print(f'[{name}] p_adopt mean={summary["mean"]:.3f} p10={summary["p10"]:.3f} p50={summary["p50"]:.3f} '
          f'p90={summary["p90"]:.3f}  max|sum-1|={gap:.2e}')
    return summary


class SurvivalModel(ABC):
    """Uniform wrapper used by los_cox.scripts.train; wraps the unchanged estimators above.

    Splits are los_cox.data.Split objects (X, labels, raw). Curves are on an integer day grid starting at 0:
    cif_adopt (adoption CIF), cif_other (other-exit CIF), surv (still in shelter = no exit of any cause).
    """
    name = 'base'
    provides_curves = True   # False for models that only predict landmark probabilities (lgbm)
    tags = ()                # extra W&B tags, e.g. how hyperparameters were chosen

    def __init__(self, **params):
        self.params = dict(params)

    @abstractmethod
    def fit(self, train, val=None):
        """Fit on train; models that select hyperparameters on validation receive `val`."""

    @abstractmethod
    def predict_curves(self, split, grid=None):
        """Return (cif_adopt, cif_other, surv), each (n, len(grid)); grid defaults to 0..90."""

    def predict_risk(self, split):
        """Adoption risk score used for the C-index: CIF_adopt(H)."""
        return self.predict_curves(split)[0][:, H]

    def predict_survival(self, split, times):
        """P(no exit of any cause by t) at integer days `times`."""
        times = np.asarray(times, dtype=int)
        return self.predict_curves(split, grid=np.arange(int(times.max()) + 1))[2][:, times]

    def tracking_info(self):
        """Extra config entries and tables to log (e.g. selected hyperparameters)."""
        return {'config': {}, 'tables': {}}

    @abstractmethod
    def feature_schema(self) -> dict:
        """Input contract for serving: feature names and dtypes."""
