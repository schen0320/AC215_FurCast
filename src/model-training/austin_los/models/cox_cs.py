"""cox_cs: wrapper around the unchanged M1 CauseSpecificCox (cause-specific Coxnet + alpha chosen on validation).

Path guard (added for combined legacy+current data): sksurv's Coxnet stops a path early when the relative deviance
improvement is small. With a huge block of tied event times (legacy: ~18k rows at the 0.5-day floor, 97% 'other'
exits) the deviance ratio starts negative, that relative test misfires after the 5th alpha, and the 'other' path
ended after 6 alphas with all coefficients zero (C-index 0.5). When a cause's path is shorter than MIN_PATH_LENGTH,
it is refit on sksurv's own automatic alpha grid in chunks of at most 5 alphas (the early-stop test only runs from
the 6th alpha of a fit), keeping warm starts inside each chunk. Paths that are already long (e.g. data v1) are
untouched, so their results do not change.
"""
import warnings

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sksurv.linear_model import CoxnetSurvivalAnalysis

from los_cox import eval_metrics as em
from los_cox.models.base import SurvivalModel, combine_cause_specific
from los_cox.models.cox_cr import C_TIE_TOL, CauseSpecificCox, _surv

MIN_PATH_LENGTH = 20
CHUNK = 5          # sksurv/glmnet only test for early stopping from the 6th alpha of a fit
CAUSES = (('adopt', 1), ('other', 2))


class DegenerateCauseWarning(UserWarning):
    """A cause-specific model selected an all-zero coefficient vector (it predicts nothing for that cause)."""


def fit_chunked_path(reference, X, y, l1_ratio, max_iter, n_alphas=100):
    """Refit a Coxnet path on sksurv's automatic grid (alpha_max of `reference`, its alpha_min_ratio_) in chunks."""
    alpha_max = float(reference.alphas_[0])
    grid = np.geomspace(alpha_max, alpha_max * reference.alpha_min_ratio_, n_alphas)
    parts = []
    for chunk in np.array_split(grid, int(np.ceil(n_alphas / CHUNK))):
        iters = max_iter
        for _ in range(3):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                part = CoxnetSurvivalAnalysis(l1_ratio=l1_ratio, alphas=chunk, fit_baseline_model=True,
                                              max_iter=iters).fit(X, y)
            if not any(issubclass(w.category, ConvergenceWarning) for w in caught):
                break
            iters *= 10
        else:
            raise RuntimeError(f'chunked Coxnet path did not converge (max_iter={iters})')
        if len(part.alphas_) != len(chunk):
            raise RuntimeError(f'chunk of {len(chunk)} alphas returned {len(part.alphas_)}')
        parts.append(part)
    model = parts[0]
    model.alphas_ = np.concatenate([p.alphas_ for p in parts])
    model.coef_ = np.hstack([p.coef_ for p in parts])
    model.offset_ = np.concatenate([p.offset_ for p in parts])
    model.deviance_ratio_ = np.concatenate([p.deviance_ratio_ for p in parts])
    model._baseline_models = tuple(b for p in parts for b in p._baseline_models)
    return model


def _cum_hazards(model, alpha, X, grid):
    """Cumulative hazards on `grid`; days past the fitted domain carry the last value (no later train events)."""
    funcs = model.predict_cumulative_hazard_function(X, alpha=alpha)
    out = np.empty((len(funcs), len(grid)))
    for i, f in enumerate(funcs):
        lo, hi = f.domain
        out[i] = f(np.clip(grid, lo, hi))
    return out


class CoxCS(SurvivalModel):
    name = 'cox_cs'
    tags = ('alpha_on_val',)

    def __init__(self, l1_ratio=0.1, max_iter=100000, c_tie_tol=C_TIE_TOL, alpha_selection='val',
                 fail_on_degenerate_cause=False, seed=None, **params):
        if alpha_selection != 'val':
            raise ValueError("only alpha_selection='val' is implemented")
        if c_tie_tol != C_TIE_TOL:
            raise ValueError(f'c_tie_tol is fixed at {C_TIE_TOL} in cox_cr; config says {c_tie_tol}')
        super().__init__(l1_ratio=l1_ratio, max_iter=max_iter, c_tie_tol=c_tie_tol,
                         alpha_selection=alpha_selection, fail_on_degenerate_cause=fail_on_degenerate_cause, **params)
        self.model = CauseSpecificCox(l1_ratio=l1_ratio, max_iter=max_iter)

    def fit(self, train, val=None):
        if val is None:
            raise ValueError('cox_cs selects alpha on validation and needs `val`')
        self.model.fit(train.X, train.labels)
        self.path_fix_ = {}
        for cause, k in CAUSES:
            attr = f'm_{cause}'
            model = getattr(self.model, attr)
            if len(model.alphas_) < MIN_PATH_LENGTH:
                warnings.warn(f'cox_cs {cause}: Coxnet path stopped after {len(model.alphas_)} alphas; '
                              f'refitting the automatic grid in chunks of {CHUNK}', stacklevel=2)
                model = fit_chunked_path(model, train.X, _surv(train.labels, k), self.params['l1_ratio'],
                                         self.params['max_iter'])
                setattr(self.model, attr, model)
                self.path_fix_[cause] = 'chunked'
            if len(model.alphas_) < MIN_PATH_LENGTH:
                raise RuntimeError(f'cox_cs {cause}: path has only {len(model.alphas_)} alphas '
                                   f'(< {MIN_PATH_LENGTH}) even after the chunked refit')
        # TODO(after legacy merge): select alpha by CV inside train instead of on validation; val metrics are
        # optimistic for alpha until then (logged as alpha_selection="val", tag alpha_on_val).
        self.model.select_alpha(val.X, val.labels, train.labels)
        self.degenerate_causes_ = [cause for cause, _ in CAUSES if not np.any(self.selected_coef(cause))]
        for cause in self.degenerate_causes_:
            message = (f'cox_cs {cause}: the selected alpha has ALL coefficients zero; this cause-specific '
                       f'model is a constant hazard (C-index 0.5)')
            if self.params['fail_on_degenerate_cause']:
                raise RuntimeError(message + ' (fail_on_degenerate_cause=true)')
            warnings.warn(message, DegenerateCauseWarning, stacklevel=2)
        self.feature_names_ = list(train.feature_names) if train.feature_names is not None else None
        self.raw_dtypes_ = {c: str(t) for c, t in train.raw.dtypes.items()}
        return self

    def selected_coef(self, cause):
        model, alpha = getattr(self.model, f'm_{cause}'), getattr(self.model, f'alpha_{cause}')
        return model.coef_[:, int(np.flatnonzero(model.alphas_ == alpha)[0])]

    def predict_curves(self, split, grid=None):
        if grid is None or np.array_equal(grid, em.GRID):
            return self.model.predict_curves(split.X)  # exactly the original code path
        grid = np.asarray(grid, dtype=float)
        m = self.model
        return combine_cause_specific(_cum_hazards(m.m_adopt, m.alpha_adopt, split.X, grid),
                                      _cum_hazards(m.m_other, m.alpha_other, split.X, grid))

    def tracking_info(self):
        m, path = self.model, self.model.alpha_path_
        grid = {e: path[path.event == e].alpha.tolist() for e in ('adopt', 'other')}
        chosen = path[path.selected].set_index('event').c_index_val
        # The selection score is NOT val/c_index: it ranks by each cause's own Cox linear predictor (adoption:
        # cause-specific hazard only), while val/c_index ranks by CIF_adopt(90), which also reflects the
        # competing-exit hazard. Same validation animals, same adoption event, same tau=90, same IPCW.
        return {'config': {'alpha_selection': 'val', 'alpha_grid': grid,
                           'alpha_selected': {'adopt': m.alpha_adopt, 'other': m.alpha_other},
                           'alpha_path_length': {e: len(v) for e, v in grid.items()},
                           'alpha_select_c_index_lp_tau90': {e: float(chosen[e]) for e in ('adopt', 'other')},
                           'n_nonzero_coef_selected': {e: int(np.count_nonzero(self.selected_coef(e))) for e, _ in CAUSES},
                           'path_fix': getattr(self, 'path_fix_', {}) or 'none',
                           'degenerate_causes': getattr(self, 'degenerate_causes_', []) or 'none'},
                'tables': {'alpha_path_val': path.rename(columns={'c_index_val': 'c_index_lp_tau90_val'})}}

    def feature_schema(self):
        from los_cox_data.furcast_data import AAC_FEATURES
        return {'model': self.name,
                'input': 'dense float64 matrix produced by train_fitted_preprocessor.joblib from raw_features',
                'n_features': len(self.feature_names_ or []),
                'features': [{'name': n, 'dtype': 'float64'} for n in (self.feature_names_ or [])],
                'raw_features': [{'name': c, 'dtype': self.raw_dtypes_.get(c, 'unknown')} for c in AAC_FEATURES],
                'preprocessor': 'train_fitted_preprocessor.joblib (in the data_uri directory)'}
