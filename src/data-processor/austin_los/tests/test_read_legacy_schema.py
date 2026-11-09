"""Small independent B snapshot checks; never fit or execute a model."""
import hashlib
import json

import pandas as pd
import pytest

from los_cox_data.read_legacy_schema import verify_legacy_schema


def refresh_manifest(root):
    files = {p.name: {'size': p.stat().st_size,
                     'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
             for p in root.iterdir() if p.name != 'artifact_manifest.json'}
    (root / 'artifact_manifest.json').write_text(json.dumps({'files': files}))


@pytest.fixture
def snapshot(tmp_path):
    root = tmp_path / 'legacy'
    root.mkdir()
    features = pd.DataFrame([
        dict(episode_id='legacy:2', species='Dog', intake_type='Stray', intake_condition='Normal',
             sex_at_intake='Male', breed_at_intake='__MISSING__', color_at_intake='__MISSING__',
             age_days_approx=365., intake_month=2),
        dict(episode_id='legacy:1', species='Cat', intake_type='Stray', intake_condition='Normal',
             sex_at_intake='Female', breed_at_intake='__MISSING__', color_at_intake='__MISSING__',
             age_days_approx=None, intake_month=1),
    ])
    labels = pd.DataFrame([
        dict(episode_id='legacy:1', animal_id='A000001', source_dataset='austin_legacy',
             prediction_time='2024-01-01T10:00:00-06:00', outcome_time='2024-01-01T16:00:00-06:00',
             censor_cutoff='2024-01-01T16:00:00-06:00', event_type=1, time=.5,
             duration_days_snapshot=.25, split='unassigned'),
        dict(episode_id='legacy:2', animal_id='A000002', source_dataset='austin_legacy',
             prediction_time='2024-02-01T10:00:00-06:00', outcome_time='2024-02-03T10:00:00-06:00',
             censor_cutoff='2024-02-03T10:00:00-06:00', event_type=2, time=2.,
             duration_days_snapshot=2., split='unassigned'),
    ])
    provenance = labels[['episode_id', 'animal_id']].rename(columns={'animal_id': 'raw_animal_id'})
    features.to_csv(root / 'intake_features.csv', index=False)
    labels.to_csv(root / 'labels_and_splits.csv', index=False)
    provenance.to_csv(root / 'episode_provenance.csv', index=False)
    (root / 'schema.json').write_text(json.dumps({
        'dataset_version': 'austin_legacy_schema_v1',
        'layer': 'B_cleaned_features_and_competing_labels',
    }))
    refresh_manifest(root)
    return root


def change_cell(root, filename, column, value):
    path = root / filename
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.loc[0, column] = value
    frame.to_csv(path, index=False)
    refresh_manifest(root)


def test_small_unassigned_observed_B_snapshot_is_read_only(snapshot):
    before = {p.name: p.read_bytes() for p in snapshot.iterdir()}
    result = verify_legacy_schema(snapshot)
    assert result['status'] == 'passed'
    assert result['episode_rows'] == 2
    assert result['split_counts'] == {'unassigned': 2}
    assert result['event_counts'] == {'1': 1, '2': 1}
    assert result['episode_order_and_raw_ids_equal'] is True
    assert result['time_order_and_inherited_floor_valid'] is True
    assert result['matrix_validation_performed'] is False
    assert result['model_executed'] is False
    assert before == {p.name: p.read_bytes() for p in snapshot.iterdir()}


@pytest.mark.parametrize('field,value', [('sha256', '0' * 64), ('size', 1)])
def test_manifest_fingerprint_tampering_is_rejected(snapshot, field, value):
    path = snapshot / 'artifact_manifest.json'
    manifest = json.loads(path.read_text())
    manifest['files']['intake_features.csv'][field] = value
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='size or SHA'):
        verify_legacy_schema(snapshot)


@pytest.mark.parametrize('change', ['extra_file', 'missing_file'])
def test_file_inventory_must_match_manifest(snapshot, change):
    if change == 'extra_file':
        (snapshot / 'unlisted.txt').write_text('extra')
    else:
        (snapshot / 'episode_provenance.csv').unlink()
    with pytest.raises(ValueError, match='files differ'):
        verify_legacy_schema(snapshot)


def test_same_bytes_symlink_is_not_a_regular_snapshot_file(snapshot, tmp_path):
    file = snapshot / 'episode_provenance.csv'
    outside = tmp_path / 'outside.csv'
    outside.write_bytes(file.read_bytes())
    file.unlink()
    file.symlink_to(outside)
    with pytest.raises(ValueError, match='regular snapshot file'):
        verify_legacy_schema(snapshot)


@pytest.mark.parametrize('corruption', ['animal_id', 'physical_order'])
def test_provenance_identity_and_order_are_checked_after_rehash(snapshot, corruption):
    path = snapshot / 'episode_provenance.csv'
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    if corruption == 'animal_id':
        frame.loc[0, 'raw_animal_id'] = 'A999999'
    else:
        frame = frame.iloc[::-1]
    frame.to_csv(path, index=False)
    refresh_manifest(snapshot)
    with pytest.raises(ValueError, match='episode/ID alignment'):
        verify_legacy_schema(snapshot)


@pytest.mark.parametrize('column,value,message', [
    ('outcome_time', '2023-12-31T10:00:00-06:00', 'follow their intake'),
    ('duration_days_snapshot', '.3', 'snapshot duration'),
    ('time', '.25', 'inherited floor'),
])
def test_observed_duration_and_floor_semantics_after_rehash(snapshot, column, value, message):
    change_cell(snapshot, 'labels_and_splits.csv', column, value)
    with pytest.raises(ValueError, match=message):
        verify_legacy_schema(snapshot)


def test_schema_delivery_cannot_be_assigned_to_formal_train(snapshot):
    change_cell(snapshot, 'labels_and_splits.csv', 'split', 'train')
    with pytest.raises(ValueError, match='remain unassigned'):
        verify_legacy_schema(snapshot)
