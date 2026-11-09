"""cox_cs: wrapper around the unchanged M1 CauseSpecificCox (cause-specific Coxnet + alpha chosen on validation)."""
import numpy as np

from los_cox import eval_metrics as em
from los_cox.models.base import SurvivalModel, combine_cause_specific
from los_cox.models.cox_cr import C_TIE_TOL, CauseSpecificCox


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

    def __init__(self, l1_ratio=0.1, max_iter=100000, c_tie_tol=C_TIE_TOL, alpha_selection='val', seed=None, **params):
        if alpha_selection != 'val':
            raise ValueError("only alpha_selection='val' is implemented")
        if c_tie_tol != C_TIE_TOL:
            raise ValueError(f'c_tie_tol is fixed at {C_TIE_TOL} in cox_cr; config says {c_tie_tol}')
        super().__init__(l1_ratio=l1_ratio, max_iter=max_iter, c_tie_tol=c_tie_tol,
                         alpha_selection=alpha_selection, **params)
        self.model = CauseSpecificCox(l1_ratio=l1_ratio, max_iter=max_iter)

    def fit(self, train, val=None):
        if val is None:
            raise ValueError('cox_cs selects alpha on validation and needs `val`')
        self.model.fit(train.X, train.labels)
        # TODO(after legacy merge): select alpha by CV inside train instead of on validation; val metrics are
        # optimistic for alpha until then (logged as alpha_selection="val", tag alpha_on_val).
        self.model.select_alpha(val.X, val.labels, train.labels)
        self.feature_names_ = list(train.feature_names) if train.feature_names is not None else None
        self.raw_dtypes_ = {c: str(t) for c, t in train.raw.dtypes.items()}
        return self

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
                           'alpha_select_c_index_lp_tau90': {e: float(chosen[e]) for e in ('adopt', 'other')}},
                'tables': {'alpha_path_val': path.rename(columns={'c_index_val': 'c_index_lp_tau90_val'})}}

    def feature_schema(self):
        from los_cox_data.furcast_data import AAC_FEATURES
        return {'model': self.name,
                'input': 'dense float64 matrix produced by train_fitted_preprocessor.joblib from raw_features',
                'n_features': len(self.feature_names_ or []),
                'features': [{'name': n, 'dtype': 'float64'} for n in (self.feature_names_ or [])],
                'raw_features': [{'name': c, 'dtype': self.raw_dtypes_.get(c, 'unknown')} for c in AAC_FEATURES],
                'preprocessor': 'train_fitted_preprocessor.joblib (in the data_uri directory)'}
