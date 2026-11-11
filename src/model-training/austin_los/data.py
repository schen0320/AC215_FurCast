"""Train/validation(/test) loading for the unified training entry point.

The split is temporal and fixed upstream (los_cox_data.furcast_data.temporal_split, CURRENT_CUTOFFS); the files
X_{split}.npz / labels_{split}.csv already hold it. No random re-splitting happens here, so `seed` cannot change
the split. Reading goes through los_cox.data_io.load_split, unchanged.
"""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from los_cox import io_utils
from los_cox.data_io import load_split

# Files that carry test rows or test labels; never fetched or opened unless include_test=True.
TEST_FILES = ('X_test.npz', 'labels_test.csv', 'labels_and_splits.csv')
SPLIT_FILES = ('X_train.npz', 'labels_train.csv', 'X_validation.npz', 'labels_validation.csv',
               'intake_features.csv', 'feature_names.json')


@dataclass
class Split:
    """One split: dense feature matrix, labels (time, event_type, ...) and labels joined with raw intake features."""
    X: np.ndarray
    labels: pd.DataFrame
    raw: pd.DataFrame
    feature_names: list = None

    def __len__(self):
        return len(self.labels)


def materialize_data(data_uri, include_test=False, log=print):
    """Local directory with the split files; for gs:// the test files are not even downloaded by default."""
    return io_utils.materialize(data_uri, exclude=() if include_test else TEST_FILES, log=log)


def load_splits(data_dir, seed=None, include_test=False):
    """Return (train, val, test_or_None) as Split objects read from a local directory.

    `seed` is accepted for interface symmetry only: the temporal split does not depend on it.
    """
    names = json.loads((Path(data_dir) / 'feature_names.json').read_text())
    train, val = (Split(*load_split(name, src=data_dir), feature_names=names) for name in ('train', 'validation'))
    splits = {'train': train, 'validation': val}
    test = None
    if include_test:
        test = Split(*load_split('test', src=data_dir), feature_names=names)
        splits['test'] = test
    assert_disjoint(splits)
    return train, val, test


def assert_disjoint(splits):
    """Raise if any two loaded splits share an episode_id or an animal_id (the split is per animal and time)."""
    keys = list(splits)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            for column in ('episode_id', 'animal_id'):
                shared = set(splits[a].labels[column]) & set(splits[b].labels[column])
                if shared:
                    raise ValueError(f'{len(shared)} {column} values appear in both {a} and {b}')


LEGACY_PREFIX = 'austin_legacy'
LOCAL_TZ = 'America/Chicago'


def filter_legacy(train, min_year):
    """Drop legacy train rows admitted before `min_year` (local intake year). Current rows, val and test are never
    touched; the preprocessor is not refit. min_year=None returns `train` unchanged. Returns (split, stats)."""
    legacy = train.labels.episode_id.astype(str).str.startswith(LEGACY_PREFIX).to_numpy()
    stats = {'legacy_min_year': min_year, 'train_rows_current': int((~legacy).sum()),
             'train_rows_legacy_total': int(legacy.sum())}
    if min_year is None:
        stats['train_rows_legacy_kept'] = stats['train_rows_legacy_total']
        return train, stats
    year = pd.to_datetime(train.labels.prediction_time, utc=True).dt.tz_convert(LOCAL_TZ).dt.year.to_numpy()
    keep = ~legacy | (year >= int(min_year))
    stats['train_rows_legacy_kept'] = int((legacy & keep).sum())
    return subset(train, keep), stats


def subset(split, mask):
    """Rows of a Split selected by a boolean mask (positions re-indexed)."""
    return Split(split.X[mask], split.labels[mask].reset_index(drop=True), split.raw[mask].reset_index(drop=True),
                 split.feature_names)
