"""B0b: Aalen-Johansen CIF lookup by group, with fallback to a coarser group and then to the overall curve."""
import numpy as np
from los_cox import eval_metrics as em
from los_cox.models.base import CurveModel


class GroupLookupCIF(CurveModel):
    """Features are not used: curves depend only on the group columns found in `raw`."""

    def __init__(self, group_cols, fallback_cols, min_n=50):
        self.group_cols, self.fallback_cols, self.min_n = list(group_cols), list(fallback_cols), min_n

    def _fit_level(self, labels, raw, cols):
        time, event = labels.time.to_numpy(), labels.event_type.to_numpy()
        curves = {}
        for key, idx in raw.groupby(cols, observed=True).indices.items():
            if len(idx) >= self.min_n:
                curves[key if isinstance(key, tuple) else (key,)] = (em.aalen_johansen_cif(time[idx], event[idx], em.GRID), len(idx))
        return curves

    def fit(self, X, labels, raw):
        self.full_ = self._fit_level(labels, raw, self.group_cols)
        self.fallback_ = self._fit_level(labels, raw, self.fallback_cols)
        self.overall_ = em.aalen_johansen_cif(labels.time, labels.event_type, em.GRID)
        return self

    def predict_curves_with_usage(self, raw):
        """Return ((cif1, cif2, surv), usage) where usage counts animals served by each level."""
        n = len(raw)
        out = np.empty((3, n, len(em.GRID)))
        level = np.full(n, 'overall', dtype=object)
        for name, cols, table in (('full', self.group_cols, self.full_), ('fallback', self.fallback_cols, self.fallback_)):
            for i, key in enumerate(zip(*(raw[c].to_numpy() for c in cols))):
                if level[i] == 'overall' and key in table:
                    out[:, i] = table[key][0]
                    level[i] = name
        for i in np.flatnonzero(level == 'overall'):
            out[:, i] = self.overall_
        usage = {name: int((level == name).sum()) for name in ('full', 'fallback', 'overall')}
        return (out[0], out[1], out[2]), usage

    def predict_curves(self, X, raw):
        curves, self.usage_ = self.predict_curves_with_usage(raw)
        return curves

    def group_sizes(self):
        return {'full': {k: v[1] for k, v in self.full_.items()}, 'fallback': {k: v[1] for k, v in self.fallback_.items()}}
