"""Small in-memory contracts for the standalone legacy B-layer projection."""
from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from los_cox_data.furcast_data import AAC_FEATURES
from los_cox_data.legacy_schema_mapping import align_legacy_features


@pytest.fixture
def tables():
    raw = [
        dict(animal_id='A000001', datetime='2024-01-01T12:00:00', animal_type='Dog',
             intake_type='Stray', intake_condition='Normal', sex_upon_intake='Intact Male',
             breed='Recorded Breed/Other', color='Black/White', age_upon_intake='2 years'),
        dict(animal_id='A000002', datetime='2024-02-02T12:00:00', animal_type='Cat',
             intake_type='Owner Surrender', intake_condition='Sick', sex_upon_intake='Spayed Female',
             breed='Recorded Cat Mix', color='White', age_upon_intake='1 year'),
    ]
    labels = pd.DataFrame([
        dict(episode_id='legacy:one', animal_id='A000001', raw_animal_id='A000001',
             prediction_time='2024-01-01T12:00:00-06:00', candidate_eligible=True,
             event_type=1, time=15.0),
        dict(episode_id='legacy:two', animal_id='A000002', raw_animal_id='A000002',
             prediction_time='2024-02-02T12:00:00-06:00', candidate_eligible=True,
             event_type=2, time=2.0),
    ])
    features = pd.DataFrame([
        dict(episode_id='legacy:two', species='Cat', intake_type='Owner Surrender',
             intake_condition='Sick', sex_at_intake='Female',
             breed_at_intake='austin_legacy::Recorded Cat Mix', color_at_intake='austin_legacy::White',
             age_days_approx=365.25, intake_month=2),
        dict(episode_id='legacy:one', species='Dog', intake_type='Stray',
             intake_condition='Normal', sex_at_intake='Male',
             breed_at_intake='austin_legacy::Recorded Breed/Other', color_at_intake='austin_legacy::Black/White',
             age_days_approx=730.5, intake_month=1),
    ])
    provenance = pd.DataFrame([
        dict(episode_id=labels.iloc[k].episode_id, source_intake_row=k,
             raw_animal_id=raw[k]['animal_id'], raw_intake_datetime=raw[k]['datetime'],
             source_intake_file='wter-evkm.json', source_outcome_file='9t4d-g238.json',
             source_outcome_rows=str(k))
        for k in [1, 0]
    ])
    current = pd.DataFrame([
        dict(episode_id=f'current:{k}', species=['Dog', 'Cat', 'Dog', 'Cat'][k],
             intake_type=['Stray', 'Owner Surrender', 'Abandoned', 'Wildlife'][k],
             intake_condition=['Normal', 'Sick', 'Injured', 'Neonate'][k],
             sex_at_intake=['Male', 'Female', 'Unknown', '__MISSING__'][k],
             breed_at_intake='Primary Breed', color_at_intake='Black',
             age_days_approx=float(k), intake_month=k + 1)
        for k in range(4)
    ])
    return features, labels, provenance, raw, current


def test_columns_order_units_and_no_input_changes(tables):
    before = deepcopy(tables)
    features, provenance, report = align_legacy_features(*tables)
    assert features.columns.tolist() == ['episode_id', *AAC_FEATURES]
    assert features.episode_id.tolist() == ['legacy:one', 'legacy:two']
    assert provenance.episode_id.tolist() == features.episode_id.tolist()
    assert features.age_days_approx.tolist() == [730.5, 365.25]
    assert features.intake_month.tolist() == [1, 2]
    assert provenance.raw_animal_id.tolist() == ['A000001', 'A000002']
    assert not report['preprocessor_fit_or_model_training']
    assert not report['episode_pairing_or_split_assignment']
    for position in [0, 1, 2, 4]:
        pd.testing.assert_frame_equal(tables[position], before[position])
    assert tables[3] == before[3]


def test_feature_vocabulary_has_no_source_qualifiers(tables):
    features, provenance, _ = align_legacy_features(*tables)
    assert features.species.tolist() == ['Dog', 'Cat']
    assert features.sex_at_intake.tolist() == ['Male', 'Female']
    assert not features.astype(str).apply(lambda column: column.str.contains('austin_legacy::')).any().any()
    assert provenance.raw_sex_upon_intake.tolist() == ['Intact Male', 'Spayed Female']
    assert not {'name', 'found_location', 'found_address'} & set(provenance.columns)


@pytest.mark.parametrize('breed,color', [('Primary Breed', 'Black'), ('Mixed/Primary', 'Black/White')])
def test_even_literal_current_breed_and_color_are_not_guessed_primary(tables, breed, color):
    tables[3][0]['breed'], tables[3][0]['color'] = breed, color
    features, provenance, report = align_legacy_features(*tables)
    assert features.breed_at_intake.eq('__MISSING__').all()
    assert features.color_at_intake.eq('__MISSING__').all()
    assert provenance.loc[0, 'raw_breed'] == breed
    assert provenance.loc[0, 'raw_color'] == color
    assert not report['breed_primary_equivalence_confirmed']
    assert not report['color_primary_equivalence_confirmed']


def test_unknown_routes_conditions_and_sex_become_marker(tables):
    tables[3][0].update(intake_type='Public Assist', intake_condition='Nursing', sex_upon_intake='Unexpected')
    features, provenance, report = align_legacy_features(*tables)
    for column in ['intake_type', 'intake_condition', 'sex_at_intake']:
        assert features.loc[0, column] == '__MISSING__'
        assert report['field_mappings'][column]['missing_marker_rows'] == 1
    assert provenance.loc[0, 'raw_intake_type'] == 'Public Assist'
    assert provenance.loc[0, 'raw_intake_condition'] == 'Nursing'


@pytest.mark.parametrize('raw_species,raw_sex,condition,expected_species,expected_sex', [
    ('Puppy', 'Neutered Male', 'Neonatal', 'Dog', 'Male'),
    ('Kitten', 'Intact Female', 'NEONATAL', 'Cat', 'Female'),
])
def test_only_explicit_species_sex_and_neonatal_aliases(tables, raw_species, raw_sex,
                                                       condition, expected_species, expected_sex):
    tables[3][0].update(animal_type=raw_species, sex_upon_intake=raw_sex, intake_condition=condition)
    features, _, _ = align_legacy_features(*tables)
    assert features.loc[0, 'species'] == expected_species
    assert features.loc[0, 'sex_at_intake'] == expected_sex
    assert features.loc[0, 'intake_condition'] == 'Neonate'


def test_age_missing_stays_missing_without_fit_or_imputation(tables):
    tables[0].loc[tables[0].episode_id.eq('legacy:one'), 'age_days_approx'] = np.nan
    features, _, report = align_legacy_features(*tables)
    assert np.isnan(features.loc[0, 'age_days_approx'])
    assert report['age_missing_rows'] == 1


def test_exact_duplicate_raw_rows_retain_all_references_and_minimum_row(tables):
    tables[3].append(deepcopy(tables[3][0]))
    extra = tables[2].loc[tables[2].episode_id.eq('legacy:one')].assign(source_intake_row=2)
    args = list(tables)
    args[2] = pd.concat([extra, tables[2]], ignore_index=True)
    features, provenance, report = align_legacy_features(*args)
    assert len(features) == 2
    assert provenance.loc[0, 'source_intake_row'] == 0
    assert provenance.loc[0, 'source_intake_rows'] == '0,2'
    assert provenance.loc[0, 'exact_duplicate_source_rows'] == 1
    assert report['exact_duplicate_source_groups'] == 1


@pytest.mark.parametrize('different', [dict(name='different'), dict(irrelevant_optional=None)])
def test_nonidentical_raw_dictionaries_are_never_dropped_as_duplicates(tables, different):
    tables[3].append({**tables[3][0], **different})
    extra = tables[2].loc[tables[2].episode_id.eq('legacy:one')].assign(source_intake_row=2)
    args = list(tables)
    args[2] = pd.concat([tables[2], extra], ignore_index=True)
    with pytest.raises(ValueError, match='not exact dictionary'):
        align_legacy_features(*args)


def test_repeated_animal_intakes_remain_separate_episodes(tables):
    tables[3][1]['animal_id'] = 'A000001'
    tables[1].loc[1, ['animal_id', 'raw_animal_id']] = 'A000001'
    tables[2].loc[tables[2].episode_id.eq('legacy:two'), 'raw_animal_id'] = 'A000001'
    features, provenance, _ = align_legacy_features(*tables)
    assert len(features) == 2 and features.episode_id.is_unique
    assert provenance.raw_animal_id.tolist() == ['A000001', 'A000001']


def test_label_physical_order_controls_projection(tables):
    args = list(tables)
    args[1] = tables[1].iloc[::-1].copy()
    features, provenance, _ = align_legacy_features(*args)
    assert features.episode_id.tolist() == ['legacy:two', 'legacy:one']
    assert provenance.source_intake_row.tolist() == [1, 0]
    assert features.age_days_approx.tolist() == [365.25, 730.5]


@pytest.mark.parametrize('where', ['label', 'raw_label', 'provenance', 'raw_record'])
def test_raw_animal_ids_are_not_guessed_or_prefix_normalized(tables, where):
    if where == 'label':
        tables[1].loc[0, 'animal_id'] = '000001'
    elif where == 'raw_label':
        tables[1].loc[0, 'raw_animal_id'] = '000001'
    elif where == 'provenance':
        tables[2].loc[tables[2].episode_id.eq('legacy:one'), 'raw_animal_id'] = '000001'
    else:
        tables[3][0]['animal_id'] = '000001'
    with pytest.raises(ValueError, match='identifier|animal ID|animal_id'):
        align_legacy_features(*tables)


@pytest.mark.parametrize('value', [-1, 1.5, 1000, np.nan, 'bad'])
def test_invalid_source_row_references_fail(tables, value):
    tables[2]['source_intake_row'] = tables[2].source_intake_row.astype(object)
    tables[2].loc[tables[2].episode_id.eq('legacy:one'), 'source_intake_row'] = value
    with pytest.raises(ValueError, match='row reference'):
        align_legacy_features(*tables)


def test_wrong_raw_timestamp_and_changed_prediction_fail(tables):
    tables[2].loc[tables[2].episode_id.eq('legacy:one'), 'raw_intake_datetime'] = '2024-01-02T12:00:00'
    with pytest.raises(ValueError, match='timestamp differs'):
        align_legacy_features(*tables)
    tables[2].loc[tables[2].episode_id.eq('legacy:one'), 'raw_intake_datetime'] = tables[3][0]['datetime']
    tables[1].loc[0, 'prediction_time'] = '2024-01-01T13:00:00-06:00'
    with pytest.raises(ValueError, match='original episode intake'):
        align_legacy_features(*tables)


@pytest.mark.parametrize('column,value', [('intake_month', 0), ('intake_month', 2),
                                        ('intake_month', 1.5), ('age_days_approx', np.inf),
                                        ('age_days_approx', -1)])
def test_invalid_reviewed_numerics_or_wrong_local_month_fail(tables, column, value):
    tables[0][column] = tables[0][column].astype(float)
    tables[0].loc[tables[0].episode_id.eq('legacy:one'), column] = value
    with pytest.raises(ValueError, match='month|Month|age'):
        align_legacy_features(*tables)


@pytest.mark.parametrize('position,column', [(0, 'age_days_approx'), (1, 'animal_id'),
                                           (2, 'raw_animal_id'), (4, 'sex_at_intake')])
def test_missing_contract_columns_fail(tables, position, column):
    args = list(tables)
    args[position] = args[position].drop(columns=column)
    with pytest.raises(ValueError, match='missing columns'):
        align_legacy_features(*args)


def test_raw_dataframe_round_trip_is_rejected(tables):
    args = list(tables)
    args[3] = pd.DataFrame(tables[3])
    with pytest.raises(TypeError, match='original list'):
        align_legacy_features(*args)


def test_noneligible_or_censored_candidates_are_not_silently_projected(tables):
    tables[1].loc[0, 'candidate_eligible'] = False
    with pytest.raises(ValueError, match='eligible'):
        align_legacy_features(*tables)
    tables[1].loc[0, 'candidate_eligible'] = True
    tables[1].loc[0, 'event_type'] = 0
    with pytest.raises(ValueError, match='event type'):
        align_legacy_features(*tables)


def test_source_qualified_current_review_is_not_the_frozen_B_vocabulary(tables):
    tables[4]['breed_at_intake'] = 'austin_current::Primary Breed'
    with pytest.raises(ValueError, match='unmodified current B'):
        align_legacy_features(*tables)
