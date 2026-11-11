"""Synthetic pairing/censor contracts; no real data, fit, or model training."""
from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from los_cox_data.contract_legacy import build_contract_legacy
from los_cox_data.furcast_data import AAC_FEATURES, CURRENT_CUTOFFS, competing_split


C = '2025-05-05T23:59:59.999999999-05:00'


def intake(animal='A000001', clock='2024-01-01T12:00:00', **extra):
    return dict(animal_id=animal, datetime=clock, animal_type='Dog',
                intake_type='Stray', intake_condition='Normal', sex_upon_intake='Intact Male',
                breed='Recorded Breed/Mix', color='Black/White', age_upon_intake='2 years', **extra)


def outcome(clock='2024-01-02T12:00:00', cause='Adoption', animal='A000001', **extra):
    return dict(animal_id=animal, datetime=clock, outcome_type=cause, **extra)


def inputs(raw=None, outcomes=None):
    raw = [intake()] if raw is None else raw
    outcomes = [outcome()] if outcomes is None else outcomes
    labels, features, provenance = [], [], []
    seen = set()
    for row, record in enumerate(raw):
        clock = pd.Timestamp(record['datetime']).tz_localize('America/Chicago')
        ep = f"austin_legacy:{record['animal_id']}:{clock.isoformat()}"
        provenance.append(dict(episode_id=ep, source_intake_row=row, raw_animal_id=record['animal_id'],
                               raw_intake_datetime=record['datetime'], source_intake_file='wter-evkm.json'))
        if ep in seen:
            continue
        seen.add(ep)
        labels.append(dict(episode_id=ep, animal_id=record['animal_id'], prediction_time=clock.isoformat(), status='paired'))
        features.append(dict(episode_id=ep, species='Dog', intake_type='austin_legacy::Stray',
                             intake_condition='austin_legacy::Normal', sex_at_intake='Male',
                             breed_at_intake='austin_legacy::Recorded Breed/Mix', color_at_intake='austin_legacy::Black/White',
                             age_days_approx=730.5, intake_month=clock.month))
    current = pd.DataFrame([dict(episode_id='current', species='Dog', intake_type='Stray',
                                 intake_condition='Normal', sex_at_intake='Male', breed_at_intake='Primary Breed',
                                 color_at_intake='Black', age_days_approx=50., intake_month=5)])
    return raw, outcomes, pd.DataFrame(features), pd.DataFrame(labels), pd.DataFrame(provenance), current


def run(tables, cutoff=C):
    return build_contract_legacy(*tables, cutoff=cutoff)


def test_nearest_strict_later_outcome_chosen_without_old_multiple_quarantine():
    tables = inputs(outcomes=[outcome('2024-01-04T12:00:00', 'Transfer'), outcome(),
                              outcome('2024-01-01T12:00:00', 'Died')])
    labels, _, trace, report = run(tables)
    assert labels.status.tolist() == ['paired']
    assert labels.event_cause.tolist() == ['adoption']
    assert labels.duration_days.tolist() == [1.]
    assert trace.source_outcome_rows.tolist() == ['1']
    assert report['outcome_equal_intake_clock_ignored_episode_count'] == 1


def test_reintakes_are_distinct_and_boundary_outcome_belongs_to_neither_equal_start():
    raw = [intake(), intake(clock='2024-01-03T12:00:00')]
    tables = inputs(raw, [outcome('2024-01-03T12:00:00'), outcome('2024-01-04T12:00:00', 'Transfer')])
    labels, _, trace, report = run(tables)
    assert labels.episode_id.is_unique
    assert labels.status.tolist() == ['contract_unmatched_censor_assumption', 'paired']
    assert labels.event_cause.tolist() == ['censored_at_legacy_cutoff', 'other_exit']
    assert labels.censor_crosses_next_intake.tolist() == [True, False]
    assert trace.source_outcome_rows.tolist() == ['', '1']
    assert report['contract_censored_crossing_next_intake_rows'] == 1


def test_same_clock_same_cause_rows_keep_all_original_references():
    tables = inputs(outcomes=[outcome(), outcome(name='DO NOT EXPORT'), outcome()])
    labels, _, trace, report = run(tables)
    assert labels.status.tolist() == ['paired']
    assert trace.source_outcome_rows.tolist() == ['0,1,2']
    assert trace.selected_outcome_rows_at_nearest_clock.tolist() == [3]
    assert report['nearest_clock_multiple_source_rows_episodes'] == 1
    assert 'name' not in trace.columns


def test_conflicting_nearest_causes_are_not_resolved_by_input_order():
    tables = inputs(outcomes=[outcome(), outcome(cause='Transfer'), outcome('2024-01-05T12:00:00')])
    labels, _, trace, _ = run(tables)
    assert labels.status.tolist() == ['quarantine_conflicting_nearest_outcome_causes']
    assert labels.event_cause.tolist() == ['unresolved']
    assert not labels.contract_censor_assumption.any()
    assert labels.outcome_time.isna().all()
    assert trace.source_outcome_rows.tolist() == ['0,1']
    tables[1].reverse()
    pd.testing.assert_series_equal(run(tables)[0].status, labels.status)


@pytest.mark.parametrize('cause', ['', None, 'Not A Verified Exit'])
def test_unknown_nearest_cause_is_not_unmatched_censor(cause):
    labels, _, _, _ = run(inputs(outcomes=[outcome(cause=cause), outcome('2024-01-05T12:00:00')]))
    assert labels.status.tolist() == ['quarantine_unknown_outcome']
    assert not labels.contract_censor_assumption.any()


@pytest.mark.parametrize('cause', ['Transfer', 'Return to Owner', 'Rto-Adopt', 'Died', 'Euthanasia', 'Disposal'])
def test_documented_non_adoption_exits_are_other(cause):
    labels, _, _, report = run(inputs(outcomes=[outcome(cause=cause)]))
    assert labels.event_cause.tolist() == ['other_exit']
    assert report['rto_adopt_observed_other_exit_rows'] == int(cause == 'Rto-Adopt')


def test_old_unmatched_intake_is_contract_censor_not_old_p99_exclusion():
    raw = [intake(clock='2014-01-01T12:00:00'), intake('A000002', '2024-01-01T12:00:00')]
    labels, _, trace, _ = run(inputs(raw, [outcome(animal='A000002')]))
    assert labels.status.iloc[0] == 'contract_unmatched_censor_assumption'
    prepared, _ = competing_split(labels, CURRENT_CUTOFFS)
    assert prepared.split.tolist() == ['train', 'train']
    assert prepared.event_type.tolist() == [0, 1]
    # competing_split itself has a 2026 train C; the orchestrator must replace
    # the legacy C/time with this adapter's explicit source-specific cutoff.
    assert labels.legacy_observation_cutoff.eq(C).all()
    assert trace.source_outcome_rows.iloc[0] == ''


def test_empty_outcomes_supports_explicit_contract_censor():
    labels, _, trace, report = run(inputs(outcomes=[]))
    assert labels.contract_censor_assumption.tolist() == [True]
    assert labels.outcome_time.isna().all()
    assert trace.source_outcome_rows.tolist() == ['']
    assert report['raw_outcome_rows'] == 0


def test_end_of_day_cutoff_accepts_may5_afternoon_and_censors_may6():
    raw = [intake(clock='2025-05-04T12:00:00'), intake('A000002', '2025-05-04T12:00:00')]
    outs = [outcome('2025-05-05T18:00:00'), outcome('2025-05-06T00:00:00', animal='A000002')]
    labels, _, trace, report = run(inputs(raw, outs))
    assert labels.status.tolist() == ['paired', 'contract_post_cutoff_censor_assumption']
    assert labels.outcome_time.isna().tolist() == [False, True]
    assert labels.observed_outcome_time.notna().all()
    assert labels.duration_days.iloc[0] == 1.25
    assert report['cutoff_utc'] == '2025-05-06T04:59:59.999999999+00:00'
    assert trace.source_outcome_rows.tolist() == ['0', '1']


def test_midnight_sensitivity_is_explicit_and_never_borrows_current_train_cutoff():
    tables = inputs([intake(clock='2025-05-04T12:00:00')], [outcome('2025-05-05T18:00:00')])
    labels, _, _, report = run(tables, '2025-05-05T00:00:00-05:00')
    assert labels.status.tolist() == ['contract_post_cutoff_censor_assumption']
    assert report['cutoff_local'] == '2025-05-05T00:00:00-05:00'
    assert 0 < labels.contract_followup_days.iloc[0] < 1


@pytest.mark.parametrize('clock', ['2024-01-02T12:00:00Z', '2024-03-10T02:30:00', '2024-11-03T01:30:00', 'bad'])
def test_invalid_offset_or_dst_outcome_quarantines_animal_timeline(clock):
    labels, _, _, report = run(inputs(outcomes=[outcome(clock), outcome()]))
    assert labels.status.tolist() == ['quarantine_timeline']
    assert report['invalid_raw_outcome_timestamp_rows'] == 1


def test_previous_full_timeline_quarantine_is_preserved():
    tables = inputs()
    tables[3].loc[0, 'status'] = 'quarantine_timeline'
    assert run(tables)[0].status.tolist() == ['quarantine_timeline']


def test_exact_intake_duplicates_deduplicate_episode_not_animal():
    record = intake()
    raw = [deepcopy(record), deepcopy(record), intake(clock='2024-01-03T12:00:00')]
    labels, _, trace, report = run(inputs(raw, [outcome(), outcome('2024-01-04T12:00:00')]))
    assert len(labels) == 2
    assert trace.source_intake_rows.tolist() == ['0,1', '2']
    assert report['exact_duplicate_intake_rows'] == 1


def test_conflicting_raw_dicts_quarantine_even_if_features_look_same():
    record = intake()
    changed = dict(record, name='Conflicting raw dictionary')
    labels, _, trace, report = run(inputs([record, changed], [outcome()]))
    assert labels.status.tolist() == ['quarantine_timeline']
    assert trace.raw_intake_dict_conflict.tolist() == [True]
    assert report['conflicting_raw_intake_episode_count'] == 1
    assert report['exact_duplicate_intake_rows'] == 0


def test_current_schema_projection_preserves_numeric_units_order_and_raw_strings():
    record = intake()
    record.update(animal_type='Kitten', intake_type='Public Assist', intake_condition='Aged',
                  sex_upon_intake='Unknown', breed='Primary Breed', color='Black')
    tables = inputs([record], [outcome()])
    tables[2].loc[0, 'age_days_approx'] = np.nan
    before = deepcopy(tables)
    labels, features, trace, report = run(tables)
    assert features.columns.tolist() == ['episode_id', *AAC_FEATURES]
    assert features.species.tolist() == ['Cat']
    assert features.intake_type.tolist() == ['Other']
    assert features.intake_condition.tolist() == ['Unknown']
    assert features.sex_at_intake.tolist() == ['Unknown']
    assert features.breed_at_intake.tolist() == ['Unknown']
    assert features.color_at_intake.tolist() == ['Unknown']
    assert features.age_days_approx.isna().all()
    assert features.intake_month.tolist() == [1]
    assert labels.animal_id.tolist() == ['A000001']
    assert labels.source_animal_key.tolist() == ['legacy_A000001']
    assert trace.raw_breed.tolist() == ['Primary Breed']
    assert not {'name', 'found_location', 'location', 'found_address'} & set(trace.columns)
    assert report['field_mappings']['intake_type']['unmapped_rows'] == 1
    assert not report['preprocessor_fit_or_model_training']
    for i in range(2, 6):
        pd.testing.assert_frame_equal(tables[i], before[i])
    assert tables[:2] == before[:2]


@pytest.mark.parametrize('field,value', [('animal_type', 'Bird'), ('intake_type', 'Euthanasia Request'), ('intake_condition', 'Dead')])
def test_cohort_filter_uses_raw_intake_not_outcome(field, value):
    record = intake()
    record[field] = value
    assert not run(inputs([record], [outcome()]))[0].cohort_eligible.any()


@pytest.mark.parametrize('mutation', ['source_id', 'source_time', 'row_oob', 'missing_episode', 'duplicate_feature', 'month_mismatch'])
def test_malformed_source_contract_fails_closed(mutation):
    tables = inputs()
    if mutation == 'source_id':
        tables[4].loc[0, 'raw_animal_id'] = '000001'
    elif mutation == 'source_time':
        tables[4].loc[0, 'raw_intake_datetime'] = '2024-01-01T13:00:00'
    elif mutation == 'row_oob':
        tables[4].loc[0, 'source_intake_row'] = 99
    elif mutation == 'missing_episode':
        tables[4].loc[0, 'episode_id'] = 'missing'
    elif mutation == 'duplicate_feature':
        tables = (*tables[:2], pd.concat([tables[2], tables[2]]), *tables[3:])
    elif mutation == 'month_mismatch':
        tables[2].loc[0, 'intake_month'] = 2
    with pytest.raises(ValueError):
        run(tables)


def test_cutoff_requires_timezone_and_output_is_reproducible():
    tables = inputs()
    with pytest.raises(ValueError, match='timezone'):
        run(tables, '2025-05-05')
    a, b = run(tables), run(tables)
    for i in range(3):
        pd.testing.assert_frame_equal(a[i], b[i])
    assert a[3] == b[3]
