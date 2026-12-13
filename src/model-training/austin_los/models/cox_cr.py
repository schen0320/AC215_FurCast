"""M1: cause-specific Coxnet (elastic net, l1_ratio=0.1) for adoption and other exit; curves via combine_cause_specific."""
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from lifelines import KaplanMeierFitter
from sklearn.exceptions import ConvergenceWarning
from sksurv.linear_model import CoxnetSurvivalAnalysis
from sksurv.metrics import concordance_index_ipcw
from sksurv.util import Surv
from los_cox import eval_metrics as em
from los_cox.models.base import CurveModel, combine_cause_specific

C_TIE_TOL = 0.002  # alphas within this C-index distance of the best count as equivalent; the strongest is kept


def _surv(labels, k):
    return Surv.from_arrays(event=(labels.event_type.to_numpy() == k), time=labels.time.to_numpy(dtype=float))


class CauseSpecificCox(CurveModel):
    def __init__(self, l1_ratio=0.1, max_iter=100000, log=print):
        self.l1_ratio, self.max_iter, self.log = l1_ratio, max_iter, log

    def _fit_one(self, X, y, name):
        max_iter = self.max_iter
        for attempt in range(3):
            model = CoxnetSurvivalAnalysis(l1_ratio=self.l1_ratio, fit_baseline_model=True, max_iter=max_iter)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                model.fit(X, y)
            if not any(issubclass(w.category, ConvergenceWarning) for w in caught):
                return model
            self.log(f'[M1] {name}: ConvergenceWarning with max_iter={max_iter}; retrying with {max_iter * 10}')
            max_iter *= 10
        raise RuntimeError(f'{name}: no convergence after max_iter={max_iter}')

    def fit(self, X, labels, raw=None):
        self.m_adopt = self._fit_one(X, _surv(labels, 1), 'adopt')
        self.m_other = self._fit_one(X, _surv(labels, 2), 'other')
        return self

    def select_alpha(self, X_val, labels_val, labels_train):
        """Pick, per cause, the strongest alpha on the fitted path whose validation C-index is within 0.002 of the best."""
        rows = []
        for k, name in ((1, 'adopt'), (2, 'other')):
            model = self.m_adopt if k == 1 else self.m_other
            y_train, y_val = _surv(labels_train, k), _surv(labels_val, k)
            scores = np.array([concordance_index_ipcw(y_train, y_val, model.predict(X_val, alpha=a), tau=em.H)[0]
                               for a in model.alphas_])
            chosen = int(np.flatnonzero(scores >= scores.max() - C_TIE_TOL)[0])  # alphas_ is decreasing
            setattr(self, f'alpha_{name}', float(model.alphas_[chosen]))
            if chosen in (0, len(model.alphas_) - 1):
                warnings.warn(f'M1 {name}: selected alpha is at the {"strongest" if chosen == 0 else "weakest"} end of the path')
            self.log(f'[M1] {name}: alpha={model.alphas_[chosen]:.5f} (path index {chosen} of {len(model.alphas_)}), '
                     f'C-index={scores[chosen]:.4f}, best={scores.max():.4f}')
            nonzero = (model.coef_ != 0).sum(axis=0)
            rows.append(pd.DataFrame({'event': name, 'path_index': np.arange(len(scores)), 'alpha': model.alphas_,
                                      'c_index_val': scores, 'n_nonzero_coef': nonzero, 'selected': np.arange(len(scores)) == chosen}))
        self.alpha_path_ = pd.concat(rows, ignore_index=True)
        return self.alpha_path_

    def _hazards(self, model, alpha, X):
        return np.vstack([f(em.GRID) for f in model.predict_cumulative_hazard_function(X, alpha=alpha)])

    def predict_curves(self, X, raw=None):
        return combine_cause_specific(self._hazards(self.m_adopt, self.alpha_adopt, X),
                                      self._hazards(self.m_other, self.alpha_other, X))

    def coef_table(self, feature_names):
        coefs = []
        for model, alpha in ((self.m_adopt, self.alpha_adopt), (self.m_other, self.alpha_other)):
            coefs.append(model.coef_[:, int(np.flatnonzero(model.alphas_ == alpha)[0])])
        table = pd.DataFrame({'feature': feature_names, 'coef_adopt': coefs[0], 'hr_adopt': np.exp(coefs[0]),
                              'coef_other': coefs[1], 'hr_other': np.exp(coefs[1])})
        table['opposite_sign'] = table.coef_adopt * table.coef_other < 0
        return table.reindex(table.coef_adopt.abs().sort_values(ascending=False).index).reset_index(drop=True)


def ph_check_plots(labels_train, raw_train, fig_dir, min_n=200):
    """log(-log S(t)) versus log t from per-level Kaplan-Meier fits for adoption; roughly parallel lines support PH."""
    saved = []
    for var in ('intake_type', 'species'):
        counts = raw_train[var].value_counts()
        levels = counts[counts >= min_n].index
        fig, ax = plt.subplots(figsize=(6.5, 4.5))
        for level in levels:
            m = (raw_train[var] == level).to_numpy()
            km = KaplanMeierFitter().fit(labels_train.time[m], labels_train.event_type[m] == 1)
            s = km.survival_function_.iloc[:, 0]
            s = s[(s > 0) & (s < 1) & (s.index > 0)]
            ax.step(np.log(s.index), np.log(-np.log(s)), where='post', label=f'{level} (n={m.sum()})')
        ax.set_xlabel('log t (days)')
        ax.set_ylabel('log(-log S(t)), adoption')
        ax.set_title(f'PH check by {var} (other exits treated as censored)')
        ax.legend(fontsize=7)
        fig.tight_layout()
        path = fig_dir / f'ph_check_{var}.png'
        fig.savefig(path, dpi=130)
        plt.close(fig)
        saved.append(path)
    return saved
