"""load_splits must reproduce the historical split exactly and never open test files by default."""
import sys

import numpy as np
import pytest

from los_cox.data import TEST_FILES, load_splits
from los_cox.data_io import SRC, load_split

pytestmark = pytest.mark.skipif(not (SRC / 'X_train.npz').exists(), reason='Austin arrays not pulled (dvc pull)')

_opened = []
_recording = [False]


def _audit(event, args):
    if _recording[0] and event == 'open' and args and isinstance(args[0], (str, bytes)):
        _opened.append(str(args[0]))


sys.addaudithook(_audit)  # audit hooks cannot be removed; recording is toggled instead


def _record(fn):
    _opened.clear()
    _recording[0] = True
    try:
        return fn(), list(_opened)
    finally:
        _recording[0] = False


def test_matches_old_load_split_and_never_opens_test():
    (train, val, test), opened = _record(lambda: load_splits(SRC, seed=42))
    assert test is None
    touched_test = [p for p in opened if p.rsplit('/', 1)[-1] in TEST_FILES]
    assert touched_test == [], touched_test
    for split, new in (('train', train), ('validation', val)):
        X_old, labels_old, raw_old = load_split(split)
        assert len(new) == len(labels_old)
        assert np.array_equal(new.labels.episode_id.to_numpy(), labels_old.episode_id.to_numpy())
        assert np.array_equal(new.X, X_old)
        assert new.raw.equals(raw_old)
    assert not set(train.labels.episode_id) & set(val.labels.episode_id)
    assert not set(train.labels.animal_id) & set(val.labels.animal_id)


def test_deterministic_across_calls():
    a_train, a_val, _ = load_splits(SRC, seed=42)
    b_train, b_val, _ = load_splits(SRC, seed=7)
    assert np.array_equal(a_train.labels.episode_id, b_train.labels.episode_id)
    assert np.array_equal(a_val.labels.episode_id, b_val.labels.episode_id)


def test_include_test_loads_disjoint_test():
    train, val, test = load_splits(SRC, include_test=True)
    assert test is not None and len(test) > 0
    assert not set(test.labels.animal_id) & (set(train.labels.animal_id) | set(val.labels.animal_id))
