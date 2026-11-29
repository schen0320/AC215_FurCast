"""lgbm: LightGBM landmark supermodel for P(adopted in (d, d+h] | in care at day d).

One binary classifier is trained on train rows stacked over the configured landmarks (label rule in
los_cox.landmark), with early stopping on the same construction of the validation split (hyperparameters on
validation, like cox_cs choosing alpha there; W&B tag hparams_on_val). No class weighting is used; this alone
does not guarantee calibration. Optional censoring_weighting='ipcw' weights train and early-stopping loss
using each split's own landmark censoring distribution. The default 'none' preserves complete-case training.
It produces no curves, so curve-based metrics (IBS, RMST, Brier@60/90 from intake) are not logged.
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from los_cox.landmark import EXTRA_FEATURES, landmark_features, stack_landmarks, stack_landmarks_ipcw
from los_cox.models.base import SurvivalModel


class LGBMLandmark(SurvivalModel):
    name = 'lgbm'
    provides_curves = False
    tags = ('hparams_on_val',)

    def __init__(self, lgbm=None, early_stopping_rounds=100, landmarks=(0, 14, 30, 60), horizon_days=30,
                 seed=42, censoring_weighting='none', **params):
        if censoring_weighting not in ('none', 'ipcw'):
            raise ValueError("censoring_weighting must be 'none' or 'ipcw'")
        super().__init__(lgbm=dict(lgbm or {}), early_stopping_rounds=early_stopping_rounds,
                         landmarks=list(landmarks), horizon_days=horizon_days, seed=seed,
                         censoring_weighting=censoring_weighting, **params)
        if any(k in (lgbm or {}) for k in ('class_weight', 'is_unbalance', 'scale_pos_weight')):
            raise ValueError('class weighting is not allowed: it breaks probability calibration')
        self.landmarks, self.horizon_days = [int(d) for d in landmarks], int(horizon_days)
        self.early_stopping_rounds, self.seed = int(early_stopping_rounds), int(seed)
        self.lgbm_params = dict(lgbm or {})
        self.censoring_weighting = censoring_weighting

    def fit(self, train, val=None):
        import lightgbm as lgb
        if val is None:
            raise ValueError('lgbm uses validation for early stopping and needs `val`')
        weight_args = {}
        if self.censoring_weighting == 'ipcw':
            X_tr, y_tr, _, w_tr, self.train_stats_ = stack_landmarks_ipcw(train, self.landmarks, self.horizon_days)
            X_va, y_va, _, w_va, self.val_stats_ = stack_landmarks_ipcw(val, self.landmarks, self.horizon_days)
            weight_args = {'sample_weight': w_tr, 'eval_sample_weight': [w_va]}
        else:
            X_tr, y_tr, _, self.train_stats_ = stack_landmarks(train, self.landmarks, self.horizon_days)
            X_va, y_va, _, self.val_stats_ = stack_landmarks(val, self.landmarks, self.horizon_days)
        if len(y_tr) == 0 or len(np.unique(y_tr)) < 2:
            raise ValueError('lgbm needs labeled training rows from both adoption classes')
        if len(y_va) == 0:
            raise ValueError('lgbm needs labeled validation rows for early stopping')
        self.feature_names_ = list(train.feature_names or [f'x{i}' for i in range(train.X.shape[1])]) + list(EXTRA_FEATURES)
        self.clf_ = lgb.LGBMClassifier(**self.lgbm_params, random_state=self.seed, deterministic=True,
                                       force_row_wise=True)
        self.clf_.fit(X_tr, y_tr, eval_X=(X_va,), eval_y=(y_va,), eval_metric='binary_logloss',
                      callbacks=[lgb.early_stopping(self.early_stopping_rounds, verbose=False),
                                 lgb.log_evaluation(0)], **weight_args)
        self.best_iteration_ = int(self.clf_.best_iteration_ or self.clf_.n_estimators)
        self.raw_dtypes_ = {c: str(t) for c, t in train.raw.dtypes.items()}
        return self

    def predict_adopt_prob(self, split, d, horizon):
        if int(horizon) != self.horizon_days:
            raise ValueError(f'lgbm was trained for horizon {self.horizon_days}, not {horizon}')
        return self.clf_.predict_proba(landmark_features(split, d))[:, 1]

    def predict_risk(self, split):
        return self.predict_adopt_prob(split, 0, self.horizon_days)

    def predict_curves(self, split, grid=None):
        raise NotImplementedError('lgbm predicts landmark probabilities only, not curves')

    def predict_survival(self, split, times):
        raise NotImplementedError('lgbm does not model survival; expected LOS stays with cox_cs')

    def importance(self, kind='gain'):
        values = self.clf_.booster_.feature_importance(importance_type=kind)
        return (pd.DataFrame({'feature': self.feature_names_, kind: values})
                .sort_values(kind, ascending=False).reset_index(drop=True))

    def tracking_info(self):
        imp = self.importance('gain')
        top = imp.head(20).iloc[::-1]
        fig, ax = plt.subplots(figsize=(7, 6))
        ax.barh(top.feature, top['gain'])
        ax.set_xlabel('total gain'); ax.set_title('lgbm feature importance (gain), top 20')
        ax.tick_params(axis='y', labelsize=7); fig.tight_layout()
        return {'config': {'best_iteration': self.best_iteration_, 'landmarks_trained': self.landmarks,
                           'censoring_weighting': getattr(self, 'censoring_weighting', 'none'),
                           'landmark_stats': {'train': self.train_stats_, 'val': self.val_stats_}},
                'tables': {'feature_importance_gain': imp},
                'figures': {'feature_importance_gain_top20': fig}}

    def feature_schema(self):
        from los_cox_data.furcast_data import AAC_FEATURES
        return {'model': self.name,
                'input': 'preprocessed float64 features (preprocessor.joblib, same directory) + landmark_day + '
                         'age_at_landmark_days (= raw age_days_approx + landmark_day, NaN if missing)',
                'output': f'P(adopted within {self.horizon_days} days | still in care at landmark_day)',
                'horizon_days': self.horizon_days, 'landmarks_trained': self.landmarks,
                'n_features': len(self.feature_names_),
                'features': [{'name': n, 'dtype': 'float64'} for n in self.feature_names_],
                'raw_features': [{'name': c, 'dtype': self.raw_dtypes_.get(c, 'unknown')} for c in AAC_FEATURES]}
