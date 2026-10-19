"""Loading of the rebuilt competing-risks matrices with leakage guards."""
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import sparse

ROOT = Path(__file__).resolve().parents[1]
AUSTIN_DATA_ENV = 'AUSTIN_DATA_DIR'
RAW_DATA_ENV = 'RAW_DATA_DIR'
RESULTS_ENV = 'RESULTS_DIR'


def raw_data_dir():
    """Original Austin JSON files; defaults to ./raw."""
    configured = os.environ.get(RAW_DATA_ENV)
    return Path(configured).resolve() if configured else ROOT / 'raw'


def results_dir():
    """Root for every pipeline output; defaults to ./results."""
    configured = os.environ.get(RESULTS_ENV)
    return Path(configured).resolve() if configured else ROOT / 'results'


DEFAULT_SRC = results_dir() / 'austin_current_competing'


def resolve_data_dir():
    configured = os.environ.get(AUSTIN_DATA_ENV)
    return Path(configured).resolve() if configured else DEFAULT_SRC


SRC = resolve_data_dir()
FEATURES = SRC / 'intake_features.csv'
LEAK_WORDS = ('outcome', 'event', 'duration', 'split', 'label', 'status', 'followup')
REQUIRED_RAW = ['species', 'intake_type', 'sex_at_intake']


def check_feature_names(names):
    """Raise if any feature name contains an outcome-related word."""
    bad = [n for n in names if any(w in n.lower() for w in LEAK_WORDS)]
    if bad:
        raise ValueError(f'Possible outcome leakage in feature names: {bad}')


def load_split(split):
    """Return (X, labels, raw): dense (n, 86) matrix, labels sorted by matrix_row, labels joined with intake features."""
    if not SRC.is_dir():
        raise FileNotFoundError(f'Austin matrices not found at {SRC}; set {AUSTIN_DATA_ENV} to their directory')
    names = json.loads((SRC / 'feature_names.json').read_text())
    check_feature_names(names)
    X = sparse.load_npz(SRC / f'X_{split}.npz').toarray().astype(np.float64)
    if X.shape[1] != len(names):
        raise ValueError(f'{split}: matrix has {X.shape[1]} columns but feature_names.json lists {len(names)}')
    labels = pd.read_csv(SRC / f'labels_{split}.csv').sort_values('matrix_row').reset_index(drop=True)
    if len(labels) != X.shape[0] or not (labels.matrix_row.to_numpy() == np.arange(len(labels))).all():
        raise ValueError(f'{split}: matrix_row must be 0..n-1 and match the matrix rows')
    features = pd.read_csv(FEATURES)
    check_feature_names([c for c in features.columns if c != 'episode_id'])
    raw = labels.merge(features, on='episode_id', how='left', validate='one_to_one')
    if len(raw) != len(labels) or raw.episode_id.duplicated().any():
        raise ValueError(f'{split}: join with intake features changed the rows')
    if raw[REQUIRED_RAW].isna().any().any():
        raise ValueError(f'{split}: missing values in {REQUIRED_RAW}')
    raw['sex_unknown'] = raw['sex_at_intake'] == 'Unknown'
    return X, labels, raw


def load_train_validation():
    """Load both splits and require that no animal appears in both."""
    train, validation = load_split('train'), load_split('validation')
    shared = set(train[1].animal_id) & set(validation[1].animal_id)
    if shared:
        raise ValueError(f'{len(shared)} animal_id values appear in both train and validation')
    return train, validation
