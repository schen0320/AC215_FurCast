"""Ridge regression baseline for days to adoption; intentionally has no probability output."""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.model_selection import GridSearchCV, GroupKFold


DEFAULT_ALPHAS = (0.01, 0.1, 1, 10, 100, 1000)


class RidgeDays:
    def __init__(self, alphas=DEFAULT_ALPHAS, n_splits=5):
        self.alphas = tuple(alphas)
        self.n_splits = n_splits

    def fit(self, X, labels):
        labels = labels.reset_index(drop=True)
        if len(X) != len(labels):
            raise ValueError('X and labels must have matching row counts')
        adopted = labels.event_type.to_numpy() == 1
        if not adopted.any():
            raise ValueError('RidgeDays requires at least one adopted training row')
        X_adopted = np.asarray(X)[adopted]
        y_log = np.log1p(labels.loc[adopted, 'time'].to_numpy(dtype=float))
        groups = labels.loc[adopted, 'animal_id'].to_numpy()
        if pd.isna(groups).any():
            raise ValueError('animal_id cannot be missing for adopted training rows')
        if len(np.unique(groups)) < self.n_splits:
            raise ValueError(f'GroupKFold requires at least {self.n_splits} distinct animals')

        cv = GroupKFold(n_splits=self.n_splits)
        alphas = sorted(set(self.alphas))
        for _ in range(10):
            splits = list(cv.split(X_adopted, y_log, groups))
            search = GridSearchCV(Ridge(fit_intercept=True), {'alpha': alphas}, cv=cv,
                                  scoring='neg_mean_absolute_error', refit=True)
            search.fit(X_adopted, y_log, groups=groups)
            selected = float(search.best_params_['alpha'])
            at_lower = selected == alphas[0]
            at_upper = selected == alphas[-1]
            if not at_lower and not at_upper:
                break
            if at_lower:
                alphas.append(alphas[0] / 10)
            if at_upper:
                alphas.append(alphas[-1] * 10)
            alphas = sorted(set(alphas))
        else:
            raise RuntimeError('Ridge alpha remained at a candidate endpoint after 10 expansions')

        self.search_ = search
        self.model_ = search.best_estimator_
        self.alpha_ = selected
        self.n_train_ = int(adopted.sum())
        self.cv_splits_ = splits
        self.alpha_path_ = pd.DataFrame({
            'alpha': search.cv_results_['param_alpha'].astype(float),
            'mean_neg_mae_log1p': search.cv_results_['mean_test_score'],
            'std_neg_mae_log1p': search.cv_results_['std_test_score'],
        }).sort_values('alpha').reset_index(drop=True)
        return self

    @staticmethod
    def to_days(log_predictions):
        return np.expm1(np.asarray(log_predictions, dtype=float))

    def predict_days(self, X):
        return self.to_days(self.model_.predict(X))