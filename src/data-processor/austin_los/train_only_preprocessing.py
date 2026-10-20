"""Example preprocessing boundary. This does not train or claim a model score."""
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from los_cox_data.furcast_data import AAC_FEATURES, feature_guard, verify_splits

def fit_austin_preprocessor(features, labels):
    feature_guard(features.columns.drop('episode_id'),'austin')
    verify_splits(labels,'episode_id','animal_id')
    merged=features.merge(labels[['episode_id','split']],on='episode_id',validate='one_to_one')
    numeric=['age_days_approx','intake_month']
    categorical=[x for x in AAC_FEATURES if x not in numeric]
    processor=ColumnTransformer([
       ('num',Pipeline([('impute',SimpleImputer(strategy='median',add_indicator=True)),
                        ('scale',StandardScaler())]),numeric),
       ('cat',Pipeline([('impute',SimpleImputer(strategy='constant',fill_value='__MISSING__')),
                        ('encode',OneHotEncoder(handle_unknown='ignore'))]),categorical)])
    train=merged.loc[merged.split.eq('train'),AAC_FEATURES]
    if train.empty:raise ValueError('No training rows')
    processor.fit(train)
    # Validation/test only call transform; no refitting or resampling outside train.
    return processor,{s:processor.transform(merged.loc[merged.split.eq(s),AAC_FEATURES])
                      for s in ['train','validation','test']}

def _month_sin_cos(x):
    a=2*np.pi*(np.asarray(x,dtype=float)-1)/12
    return np.column_stack([np.sin(a),np.cos(a)])

def _month_names(transformer,names):
    return np.array(['intake_month_sin','intake_month_cos'],dtype=object)

MIN_CATEGORY_COUNT=20

def fit_competing_preprocessor(features, labels):
    """Train-only fit: log1p+standardized age, sin/cos month, one-hot categoricals (rare levels pooled)."""
    feature_guard(features.columns.drop('episode_id'),'austin')
    verify_splits(labels,'episode_id','animal_id')
    merged=features.merge(labels[['episode_id','split']],on='episode_id',validate='one_to_one')
    categorical=[x for x in AAC_FEATURES if x not in ('age_days_approx','intake_month')]
    processor=ColumnTransformer([
       ('age',Pipeline([('impute',SimpleImputer(strategy='median',add_indicator=True)),
                        ('log1p',FunctionTransformer(np.log1p,feature_names_out='one-to-one')),
                        ('scale',StandardScaler())]),['age_days_approx']),
       ('month',FunctionTransformer(_month_sin_cos,feature_names_out=_month_names),['intake_month']),
       ('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),
                        ('encode',OneHotEncoder(handle_unknown='ignore',min_frequency=MIN_CATEGORY_COUNT))]),categorical)])
    train=merged.loc[merged.split.eq('train'),AAC_FEATURES]
    if train.empty:raise ValueError('No training rows')
    processor.fit(train)
    return processor,{s:processor.transform(merged.loc[merged.split.eq(s),AAC_FEATURES])
                      for s in ['train','validation','test']}
