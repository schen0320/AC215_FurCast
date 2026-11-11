"""Small synthetic failure cases for the restored-artifact verifier only."""
import hashlib
import json

import joblib
import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from los_cox_data.verify_merged_artifacts import verify_artifacts


LABEL_COLUMNS = ['episode_id', 'animal_id', 'prediction_time', 'censor_cutoff',
                 'event_type', 'time', 'event_cause_snapshot',
                 'duration_days_snapshot', 'matrix_row']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def refresh_manifest(root):
    entries = {path.name: {'size': path.stat().st_size, 'sha256': digest(path)}
               for path in root.iterdir() if path.name != 'artifact_manifest.json'}
    (root/'artifact_manifest.json').write_text(json.dumps({'files': entries}))


@pytest.fixture
def artifacts(tmp_path):
    root = tmp_path/'artifacts'
    root.mkdir()
    features = []
    shapes = {}
    for split in ('train', 'validation', 'test'):
        start, cutoff = {
            'train': ('2025-06-01T10:00:00-05:00', '2026-01-01T00:00:00-06:00'),
            'validation': ('2026-03-01T10:00:00-06:00', '2026-07-01T00:00:00-05:00'),
            'test': ('2026-08-01T10:00:00-05:00', '2026-10-11T19:00:00-05:00'),
        }[split]
        rows = []
        for number in range(2):
            episode = f'{split}:{number}'
            rows.append(dict(episode_id=episode, animal_id=f'{split}-animal:{number}',
                             prediction_time=start, censor_cutoff=cutoff,
                             event_type=1, time=2., event_cause_snapshot='adoption',
                             duration_days_snapshot=2., matrix_row=number))
            features.append(dict(episode_id=episode, species='Dog', intake_type='Stray',
                                 intake_condition='Normal', sex_at_intake='Male',
                                 breed_at_intake='Hound', color_at_intake='Black',
                                 age_days_approx=100., intake_month=1))
        pd.DataFrame(rows, columns=LABEL_COLUMNS).to_csv(root/f'labels_{split}.csv', index=False)
        sparse.save_npz(root/f'X_{split}.npz', sparse.csr_matrix([[1.], [2.]]))
        shapes[split] = [2, 1]
    pd.DataFrame(features).to_csv(root/'intake_features.csv', index=False)
    (root/'feature_names.json').write_text(json.dumps(['age__age_days_approx']))
    (root/'audit.json').write_text(json.dumps(dict(matrix_shapes=shapes,
        training_ready=False, delivery_status='blocked_legacy_identity')))
    refresh_manifest(root)
    return root


def test_valid_small_fixture_is_read_only_and_does_not_deserialize_without_opt_in(artifacts, monkeypatch):
    def forbidden_load(*args, **kwargs):
        raise AssertionError('Transformer loading was not requested')
    monkeypatch.setattr(joblib, 'load', forbidden_load)
    before = {path.name: digest(path) for path in artifacts.iterdir()}
    result = verify_artifacts(artifacts)
    assert result['status'] == 'passed'
    assert result['training_ready'] is False
    assert before == {path.name: digest(path) for path in artifacts.iterdir()}


def test_bad_manifest_sha_is_rejected_before_transformer_deserialization(artifacts, monkeypatch):
    manifest_path = artifacts/'artifact_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    manifest['files']['audit.json']['sha256'] = '0'*64
    manifest_path.write_text(json.dumps(manifest))
    def forbidden_load(*args, **kwargs):
        raise AssertionError('Unverified artifact must not be deserialized')
    monkeypatch.setattr(joblib, 'load', forbidden_load)
    with pytest.raises(ValueError):
        verify_artifacts(artifacts, verify_transformer=True)


@pytest.mark.parametrize('entry', ['directory', 'same_bytes_symlink'])
def test_nonregular_or_unlisted_entry_is_rejected(artifacts, tmp_path, entry):
    if entry == 'directory':
        (artifacts/'unexpected').mkdir()
    else:
        file = artifacts/'intake_features.csv'
        outside = tmp_path/'outside.csv'
        outside.write_bytes(file.read_bytes())
        file.unlink()
        file.symlink_to(outside)
        # Name, size and bytes still match; only the symlink safety rule rejects it.
    with pytest.raises(ValueError):
        verify_artifacts(artifacts)


@pytest.mark.parametrize('corruption', ['nonfinite_matrix', 'wrong_row_count', 'wrong_label_order'])
def test_semantic_corruption_is_rejected_even_after_manifest_hashes_are_updated(artifacts, corruption):
    if corruption == 'nonfinite_matrix':
        sparse.save_npz(artifacts/'X_validation.npz', sparse.csr_matrix([[np.nan], [2.]]))
    elif corruption == 'wrong_row_count':
        sparse.save_npz(artifacts/'X_validation.npz', sparse.csr_matrix([[1.]]))
    else:
        labels = artifacts/'labels_validation.csv'
        pd.read_csv(labels).iloc[::-1].to_csv(labels, index=False)
    refresh_manifest(artifacts)
    with pytest.raises(ValueError):
        verify_artifacts(artifacts)
