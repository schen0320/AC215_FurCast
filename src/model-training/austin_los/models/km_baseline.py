"""km_baseline: population-average Aalen-Johansen curves from train (the competing-risks analogue of KM).

Identical to the `null` / `population_average` reference in run_eval.py and train_baselines.py.
"""
import numpy as np

from los_cox import eval_metrics as em
from los_cox.models.base import SurvivalModel


class KMBaseline(SurvivalModel):
    name = 'km_baseline'

    def fit(self, train, val=None):
        self.time_ = train.labels.time.to_numpy(dtype=float)
        self.event_ = train.labels.event_type.to_numpy(dtype=int)
        return self

    def predict_curves(self, split, grid=None):
        grid = em.GRID if grid is None else np.asarray(grid)
        curves = em.aalen_johansen_cif(self.time_, self.event_, grid)
        return tuple(np.tile(c, (len(split), 1)) for c in curves)

    def tracking_info(self):
        return {'config': {'n_train': int(len(self.time_))}, 'tables': {}}

    def feature_schema(self):
        return {'model': self.name, 'input': 'none', 'features': [],
                'note': 'Same curve for every animal; no inputs are used.'}
