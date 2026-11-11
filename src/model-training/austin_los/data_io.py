"""Loading of the rebuilt competing-risks matrices with leakage guards."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import sparse
from los_cox.paths import CURRENT_ARRAYS_DIR, DATA_DIR, RESULTS_DIR

def raw_data_dir():
    """Original acquired input data, treated as read-only."""
    return DATA_DIR


def results_dir():
    """Root for every pipeline output."""
    return RESULTS_DIR


DEFAULT_SRC = CURRENT_ARRAYS_DIR


def resolve_data_dir():
    return DEFAULT_SRC


SRC = resolve_data_dir()
FEATURES = SRC / 'intake_features.csv'
LEAK_WORDS = ('outcome', 'event', 'duration', 'split', 'label', 'status', 'followup')
REQUIRED_RAW = ['species', 'intake_type', 'sex_at_intake']


def check_feature_names(names):
    """Raise if any feature name contains an outcome-related word."""
    bad = [n for n in names if any(w in n.lower() for w in LEAK_WORDS)]
    if bad:
        raise ValueError(f'Possible outcome leakage in feature names: {bad}')


def load_aligned_feature_labels(input_dir):
    """Read and validate B-layer tables without opening matrices or artifacts.

    Identifiers remain opaque CSV strings. Features are returned in the physical
    label order; ``unassigned`` never becomes a training/evaluation split. This
    validates table readability, not matrix/model compatibility or train readiness.
    """
    from los_cox_data.furcast_data import AAC_FEATURES

    root = Path(input_dir)
    # Disabling CSV NA inference preserves IDs such as "NA" and leading zeroes.
    features = pd.read_csv(root / 'intake_features.csv', dtype=str, keep_default_na=False)
    labels = pd.read_csv(root / 'labels_and_splits.csv', dtype=str, keep_default_na=False)
    expected_features = ['episode_id', *AAC_FEATURES]
    if set(features.columns) != set(expected_features):
        raise ValueError('Features must contain exactly episode_id and the eight AAC intake columns')
    required_labels = {'episode_id', 'animal_id', 'prediction_time', 'split', 'event_type', 'time'}
    if not required_labels.issubset(labels.columns):
        raise ValueError(f'Missing label columns: {sorted(required_labels - set(labels.columns))}')
    for name, table in [('features', features), ('labels', labels)]:
        if table.episode_id.str.fullmatch(r'\s*').any() or table.episode_id.duplicated().any():
            raise ValueError(f'{name}: episode_id must be nonempty and unique')
    if labels.animal_id.str.fullmatch(r'\s*').any():
        raise ValueError('animal_id must be nonempty original text')
    if set(features.episode_id) != set(labels.episode_id):
        raise ValueError('Feature and label episode_id sets must be identical')

    def numeric(table, column):
        missing = table[column].eq('')
        values = pd.to_numeric(table[column].mask(missing), errors='coerce')
        if (values.isna() & ~missing).any() or not np.isfinite(values.loc[~missing]).all():
            raise ValueError(f'{column} must be numeric and finite when present')
        return values

    age = numeric(features, 'age_days_approx')
    if age.dropna().lt(0).any():
        raise ValueError('age_days_approx must be nonnegative or missing')
    features['age_days_approx'] = age
    month = numeric(features, 'intake_month')
    if month.isna().any() or not (month.between(1, 12) & month.eq(np.floor(month))).all():
        raise ValueError('intake_month must be an integer in 1..12')
    features['intake_month'] = month.astype(int)
    categorical = [c for c in AAC_FEATURES if c not in ('age_days_approx', 'intake_month')]
    features[categorical] = features[categorical].replace('', pd.NA)

    allowed_splits = {'unassigned', 'train', 'validation', 'val', 'test', 'excluded', 'quarantined'}
    if not labels.split.isin(allowed_splits).all():
        raise ValueError('Unrecognized or missing split')
    for value in labels.prediction_time.unique():
        try:
            timestamp = pd.Timestamp(value)
            valid = not pd.isna(timestamp) and timestamp.tzinfo is not None and timestamp.utcoffset() is not None
        except (ValueError, TypeError, OverflowError):
            valid = False
        if not valid:
            raise ValueError('prediction_time must include an explicit timezone or UTC offset')
    event, time = numeric(labels, 'event_type'), numeric(labels, 'time')
    if not event.dropna().isin([0, 1, 2]).all() or time.dropna().le(0).any():
        raise ValueError('event_type must be 0/1/2 and time must be positive when present')
    required = ~labels.split.isin(['excluded', 'quarantined'])
    if (event.isna() | time.isna()).loc[required].any():
        raise ValueError('Assigned and unassigned rows require event_type and positive time')
    labels['event_type'], labels['time'] = event.astype('Int64'), time
    aligned = features.set_index('episode_id').loc[labels.episode_id].reset_index()
    aligned = aligned[expected_features]
    schema_path = root / 'schema.json'
    schema = json.loads(schema_path.read_text()) if schema_path.exists() else None
    if schema_path.exists() and not isinstance(schema, dict):
        raise ValueError('schema.json must contain an object')
    metadata = {
        'delivery_layer': 'B', 'table_schema_validated': True, 'rows': len(labels),
        'feature_columns': expected_features, 'split_counts': labels.split.value_counts().to_dict(),
        'schema': schema, 'matrix_validation_performed': False,
        'preprocessing_performed': False, 'training_readiness_assessed': False,
        'model_compatibility_assessed': False, 'raw_identifiers_normalized': False,
    }
    return aligned, labels, metadata


def load_split(split, src=None):
    """Return (X, labels, raw): dense (n, n_features) matrix, labels sorted by matrix_row, labels joined with intake features.

    `src` defaults to the FURCAST_ROOT-based SRC directory; pass a directory to read the same files elsewhere.
    """
    src = SRC if src is None else Path(src)
    if not src.is_dir():
           raise FileNotFoundError(f'Austin matrices not found at {src}; set FURCAST_ROOT to the project root')
    names = json.loads((src / 'feature_names.json').read_text())
    check_feature_names(names)
    X = sparse.load_npz(src / f'X_{split}.npz').toarray().astype(np.float64)
    if X.shape[1] != len(names):
        raise ValueError(f'{split}: matrix has {X.shape[1]} columns but feature_names.json lists {len(names)}')
    labels = pd.read_csv(src / f'labels_{split}.csv').sort_values('matrix_row').reset_index(drop=True)
    if len(labels) != X.shape[0] or not (labels.matrix_row.to_numpy() == np.arange(len(labels))).all():
        raise ValueError(f'{split}: matrix_row must be 0..n-1 and match the matrix rows')
    features = pd.read_csv(FEATURES if src == SRC else src / 'intake_features.csv')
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
