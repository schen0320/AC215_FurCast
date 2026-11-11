"""Exercise the v2 raw-legacy adapter without any frozen-v1 reference dependency."""
import importlib.util
import json
from pathlib import Path

import joblib
import pandas as pd
from scipy import sparse

from los_cox_data.build_combined import build_combined
def fixture_module(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


current_bundle = fixture_module('test_contract_plan').current_bundle
legacy = fixture_module('test_contract_legacy')
intake, outcome = legacy.intake, legacy.outcome


def test_combined_from_raw_keeps_current_eval_and_adds_legacy_only_to_train(tmp_path):
    current = tmp_path/'current'; current.mkdir()
    features, master, frames = current_bundle()
    features.to_csv(current/'intake_features.csv', index=False)
    master.to_csv(current/'labels_and_splits.csv', index=False)
    for split, frame in frames.items():
        frame.to_csv(current/f'labels_{split}.csv', index=False)
    before = {p.name:p.read_bytes() for p in current.iterdir()}
    raw = tmp_path/'raw'; raw.mkdir()
    intakes = [intake(), intake(animal='A000002', clock='2014-01-01T12:00:00')]
    outcomes = [outcome(), outcome(animal='A000002', clock='2014-01-02T12:00:00')]
    (raw/'wter-evkm.json').write_text(json.dumps(intakes))
    (raw/'9t4d-g238.json').write_text(json.dumps(outcomes))
    combined = tmp_path/'combined'
    audit = build_combined(raw, current, combined)
    assert {p.name:p.read_bytes() for p in current.iterdir()} == before
    assert audit['release_ready'] is False
    assert audit['plan']['removed_current_train_rows'] == 0
    assert audit['plan']['train_origin_event_counts']['legacy']['rows'] == 2
    train = pd.read_csv(combined/'labels_train.csv')
    assert train.episode_id.iloc[:len(frames['train'])].tolist() == frames['train'].episode_id.tolist()
    assert train.iloc[2:].animal_id.str.startswith('legacy_').all()
    for split in ('validation','test'):
        assert (combined/f'labels_{split}.csv').read_bytes() == before[f'labels_{split}.csv']
    names = json.loads((combined/'feature_names.json').read_text())
    processor = joblib.load(combined/'train_fitted_preprocessor.joblib')
    assert processor.get_feature_names_out().tolist() == names
    # Evaluation-only Cat category must never enter the fitted vocabulary.
    assert processor.named_transformers_['cat'].named_steps['encode'].categories_[0].tolist() == ['Dog']
    assert sparse.load_npz(combined/'X_train.npz').shape == (4,len(names))
