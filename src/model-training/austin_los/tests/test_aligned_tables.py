"""B-layer table contracts; no matrix, transformer or model is needed."""
import json

import pandas as pd
import pytest

from los_cox.data_io import load_aligned_feature_labels


@pytest.fixture
def tables(tmp_path):
    features = pd.DataFrame([
        dict(episode_id='0002', species='Dog', intake_type='Stray', intake_condition='Normal',
             sex_at_intake='Male', breed_at_intake='__MISSING__', color_at_intake='Black',
             age_days_approx=200., intake_month=2),
        dict(episode_id=' NA ', species='Cat', intake_type='Owner Surrender', intake_condition=None,
             sex_at_intake='Unknown', breed_at_intake='__MISSING__', color_at_intake=None,
             age_days_approx=None, intake_month=1),
    ])
    labels = pd.DataFrame([
        dict(episode_id=' NA ', animal_id='000012', raw_animal_id=' NA ',
             prediction_time='2024-01-01T10:00:00-06:00', split='unassigned', event_type=1, time=.5),
        dict(episode_id='0002', animal_id=' A123456 ', raw_animal_id='0012',
             prediction_time='2024-02-01T10:00:00Z', split='unassigned', event_type=2, time=4.),
    ])
    features.to_csv(tmp_path / 'intake_features.csv', index=False)
    labels.to_csv(tmp_path / 'labels_and_splits.csv', index=False)
    return tmp_path


def modify(root, table, column, value, row=0):
    path = root / table
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.loc[row, column] = value
    frame.to_csv(path, index=False)


def test_aligns_features_to_physical_label_order_and_preserves_opaque_ids(tables, monkeypatch):
    import scipy.sparse
    def forbidden(*args, **kwargs):
        raise AssertionError('B reader must not open a matrix')
    monkeypatch.setattr(scipy.sparse, 'load_npz', forbidden)
    before = {p.name: p.read_bytes() for p in tables.iterdir()}
    features, labels, meta = load_aligned_feature_labels(tables)
    assert features.episode_id.tolist() == labels.episode_id.tolist() == [' NA ', '0002']
    assert features.species.tolist() == ['Cat', 'Dog']
    assert labels.animal_id.tolist() == ['000012', ' A123456 ']
    assert labels.raw_animal_id.tolist() == [' NA ', '0012']
    assert labels.split.eq('unassigned').all()
    assert features.age_days_approx.isna().tolist() == [True, False]
    assert features.intake_condition.isna().tolist() == [True, False]
    assert meta['schema'] is None
    assert meta['matrix_validation_performed'] is False
    assert meta['training_readiness_assessed'] is False
    assert before == {p.name: p.read_bytes() for p in tables.iterdir()}


def test_optional_schema_is_metadata_not_a_training_authorization(tables):
    (tables / 'schema.json').write_text(json.dumps({'training_ready': True, 'identity': 'unverified'}))
    _, _, meta = load_aligned_feature_labels(tables)
    assert meta['schema']['identity'] == 'unverified'
    assert meta['training_readiness_assessed'] is False
    assert meta['matrix_validation_performed'] is False


@pytest.mark.parametrize('opaque_id', ['NA', 'nan', 'null', ' 00012 '])
def test_identifier_text_is_not_inferred_as_missing_or_normalized(tables, opaque_id):
    modify(tables, 'intake_features.csv', 'episode_id', opaque_id)
    modify(tables, 'labels_and_splits.csv', 'episode_id', opaque_id, row=1)
    modify(tables, 'labels_and_splits.csv', 'raw_animal_id', opaque_id, row=1)
    features, labels, _ = load_aligned_feature_labels(tables)
    assert labels.episode_id.iloc[1] == features.episode_id.iloc[1] == opaque_id
    assert labels.raw_animal_id.iloc[1] == opaque_id


@pytest.mark.parametrize('table,column', [
    ('intake_features.csv', 'episode_id'), ('labels_and_splits.csv', 'episode_id'),
    ('labels_and_splits.csv', 'animal_id'),
])
@pytest.mark.parametrize('value', ['', ' \t '])
def test_required_identifiers_must_not_be_empty_or_only_whitespace(tables, table, column, value):
    modify(tables, table, column, value)
    with pytest.raises(ValueError, match='nonempty'):
        load_aligned_feature_labels(tables)


@pytest.mark.parametrize('split', ['excluded', 'quarantined'])
def test_review_only_rows_allow_missing_event_and_time(tables, split):
    modify(tables, 'labels_and_splits.csv', 'split', split)
    modify(tables, 'labels_and_splits.csv', 'event_type', '')
    modify(tables, 'labels_and_splits.csv', 'time', '')
    _, labels, _ = load_aligned_feature_labels(tables)
    assert pd.isna(labels.event_type.iloc[0]) and pd.isna(labels.time.iloc[0])


@pytest.mark.parametrize('split', ['unassigned', 'train', 'validation', 'val', 'test'])
def test_model_label_rows_require_event_and_time(tables, split):
    modify(tables, 'labels_and_splits.csv', 'split', split)
    modify(tables, 'labels_and_splits.csv', 'time', '')
    with pytest.raises(ValueError):
        load_aligned_feature_labels(tables)


@pytest.mark.parametrize('column,value', [
    ('age_days_approx', '-1'), ('age_days_approx', 'inf'), ('age_days_approx', 'invalid'),
    ('intake_month', ''), ('intake_month', '0'), ('intake_month', '13'),
    ('intake_month', '1.5'), ('intake_month', 'nan'),
])
def test_feature_numeric_domains(tables, column, value):
    modify(tables, 'intake_features.csv', column, value)
    with pytest.raises(ValueError):
        load_aligned_feature_labels(tables)


@pytest.mark.parametrize('column,value', [
    ('event_type', ''), ('event_type', '3'), ('event_type', '1.5'), ('event_type', 'inf'),
    ('time', '0'), ('time', '-1'), ('time', 'inf'), ('time', 'bad'),
    ('prediction_time', ''), ('prediction_time', '2024-01-01T10:00:00'),
    ('prediction_time', 'not-a-date'), ('split', 'training'),
])
def test_label_domains_and_explicit_timezone(tables, column, value):
    modify(tables, 'labels_and_splits.csv', column, value)
    with pytest.raises(ValueError):
        load_aligned_feature_labels(tables)


@pytest.mark.parametrize('corruption', ['extra_feature', 'missing_feature', 'duplicate_feature',
                                       'duplicate_label', 'missing_join', 'empty_id'])
def test_feature_allowlist_and_one_to_one_complete_identity_join(tables, corruption):
    f = tables / 'intake_features.csv'
    l = tables / 'labels_and_splits.csv'
    features = pd.read_csv(f, dtype=str, keep_default_na=False)
    labels = pd.read_csv(l, dtype=str, keep_default_na=False)
    if corruption == 'extra_feature':
        features['outcome_type'] = 'Adoption'
    elif corruption == 'missing_feature':
        features = features.drop(columns='species')
    elif corruption == 'duplicate_feature':
        features.loc[1, 'episode_id'] = features.loc[0, 'episode_id']
    elif corruption == 'duplicate_label':
        labels.loc[1, 'episode_id'] = labels.loc[0, 'episode_id']
    elif corruption == 'missing_join':
        features.loc[0, 'episode_id'] = 'different'
    else:
        features.loc[0, 'episode_id'] = ''
    features.to_csv(f, index=False)
    labels.to_csv(l, index=False)
    with pytest.raises(ValueError):
        load_aligned_feature_labels(tables)


@pytest.mark.parametrize('value', ['[]', 'null'])
def test_schema_metadata_must_be_an_object(tables, value):
    (tables / 'schema.json').write_text(value)
    with pytest.raises(ValueError):
        load_aligned_feature_labels(tables)
