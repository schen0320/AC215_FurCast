"""Synthetic MS3 preprocessing contracts; no prediction model or acquired data.

Fixtures exercise identity authorization, observed-event labels, immutable
evaluation order and training-only transformer fit. They are not dataset scores.
"""
import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from los_cox_data.export_merged_competing import (
    deterministic_sparse_npz, export_review, identity_reference, load_frozen,
    verify_active_labels, verify_frozen_eval,
)
from los_cox_data.furcast_data import AAC_FEATURES
from los_cox_data.merged_episodes import (
    apply_identity_review, harmonize_features, legacy_candidates,
)
from los_cox_data.train_only_preprocessing import fit_competing_preprocessor


CUTOFF = '2026-01-01T00:00:00-06:00'
FROZEN_COLUMNS = ['episode_id', 'animal_id', 'prediction_time', 'censor_cutoff',
                  'event_type', 'time', 'event_cause_snapshot',
                  'duration_days_snapshot', 'matrix_row']


def intake(animal='A000001', at='2024-01-01T10:00:00', **changes):
    result = dict(animal_id=animal, datetime=at, animal_type='Dog',
                  intake_type='Stray', intake_condition='Normal',
                  sex_upon_intake='Intact Male', breed='Hound Mix',
                  color='Black/White', age_upon_intake='2 years')
    result.update(changes)
    return result


def outcome(animal='A000001', at='2024-01-03T10:00:00', kind='Adoption'):
    return dict(animal_id=animal, datetime=at, outcome_type=kind)


def candidate(animal='A000001', start='2024-01-01T10:00:00-06:00',
              end='2024-01-03T10:00:00-06:00', event=1):
    duration = (pd.Timestamp(end) - pd.Timestamp(start)).total_seconds() / 86400
    return dict(episode_id=f'legacy:{animal}:{start}', animal_id=animal,
                prediction_time=start, outcome_time=end, censor_cutoff=end,
                candidate_eligible=True, event_type=event, time=max(duration, .5),
                exclusion_reason='identity_unverified')


def current(animal='10001', split='train', start='2025-06-01T10:00:00-05:00',
            end='2025-06-03T10:00:00-05:00', event=1):
    return dict(episode_id=f'current:{animal}:{start}', animal_id=animal,
                prediction_time=start, outcome_time=end, split=split,
                event_type=event,
                event_cause_snapshot={0: 'unresolved', 1: 'adoption', 2: 'other_exit'}[event])


def review(animal='A000001', target='', status='reviewed_no_current_match'):
    return dict(legacy_animal_id=animal, current_animal_id=target, status=status)


def features(ids, ages=None):
    ages = [100.] * len(ids) if ages is None else ages
    return pd.DataFrame([dict(episode_id=key, species='Dog', intake_type='Stray',
                             intake_condition='Normal', sex_at_intake='Male',
                             breed_at_intake='Hound', color_at_intake='Black',
                             age_days_approx=age, intake_month=1)
                         for key, age in zip(ids, ages)])


def frozen_fixture(root):
    root.mkdir()
    records, frames = [], {}
    for split, count, start in [('train', 3, '2025-06-01T10:00:00-05:00'),
                                ('validation', 2, '2026-03-01T10:00:00-06:00'),
                                ('test', 1, '2026-08-01T10:00:00-05:00')]:
        cutoff = {'train': CUTOFF, 'validation': '2026-07-01T00:00:00-05:00',
                  'test': '2026-10-11T19:00:00-05:00'}[split]
        frame = pd.DataFrame([dict(episode_id=f'{split}:{i}', animal_id=f'{split}-animal:{i}',
                                   prediction_time=start, censor_cutoff=cutoff,
                                   event_type=1, time=1., event_cause_snapshot='adoption',
                                   duration_days_snapshot=1., matrix_row=i)
                              for i in range(count)], columns=FROZEN_COLUMNS)
        frame.to_csv(root/f'labels_{split}.csv', index=False)
        frames[split] = frame
        records.append(frame.drop(columns='matrix_row').assign(split=split))
    master = pd.concat(records, ignore_index=True)
    master.to_csv(root/'labels_and_splits.csv', index=False)
    features(master.episode_id.tolist()).to_csv(root/'intake_features.csv', index=False)
    return frames


def test_harmonization_is_intake_only_copy_and_does_not_invent_fine_taxonomy():
    original = features(['a', 'b', 'c'])
    original['sex_at_intake'] = ['Neutered Male', 'Spayed Female', 'Unknown']
    original['species'] = ['Puppy', 'Kitten', 'Dog']
    original['intake_condition'] = ['Neonatal', 'Normal', 'Normal']
    original['breed_at_intake'] = ['Hound Mix', 'Domestic Shorthair Mix', 'Hound']
    before = original.copy(deep=True)
    result, audit = harmonize_features(original, 'legacy')
    pd.testing.assert_frame_equal(original, before)
    assert result.columns.tolist() == ['episode_id', *AAC_FEATURES]
    assert result.episode_id.tolist() == original.episode_id.tolist()
    assert result.sex_at_intake.tolist() == ['Male', 'Female', 'Unknown']
    assert result.species.tolist() == ['Dog', 'Cat', 'Dog']
    assert result.intake_condition.iloc[0] == 'Neonate'
    assert result.breed_at_intake.iloc[0].endswith('Hound Mix')
    assert result.breed_at_intake.iloc[0] != 'Hound'
    assert isinstance(audit, dict)


@pytest.mark.parametrize('extra', ['event_type', 'time', 'outcome_time', 'animal_id'])
def test_harmonization_rejects_label_or_identifier_columns(extra):
    frame = features(['a']).assign(**{extra: 1})
    with pytest.raises(ValueError):
        harmonize_features(frame, 'current')


def test_harmonization_preserves_source_distinction_when_equivalence_is_unreviewed():
    frame = features(['a'])
    frame['intake_condition'] = 'Unreviewed condition'
    legacy, _ = harmonize_features(frame, 'legacy')
    present, _ = harmonize_features(frame, 'current')
    assert legacy.intake_condition.iloc[0] != present.intake_condition.iloc[0]
    assert 'Unreviewed condition' in legacy.intake_condition.iloc[0]
    assert 'Unreviewed condition' in present.intake_condition.iloc[0]


@pytest.mark.parametrize('month', [0, 13, 1.5, np.nan, np.inf])
def test_harmonization_rejects_invalid_month(month):
    with pytest.raises(ValueError):
        harmonize_features(features(['a']).assign(intake_month=month), 'current')


def test_legacy_reintakes_are_unique_observed_events_and_raw_inputs_are_unchanged():
    ii = pd.DataFrame([intake(), intake(at='2024-03-01T10:00:00')])
    oo = pd.DataFrame([outcome(), outcome(at='2024-03-04T10:00:00', kind='Transfer')])
    ii_before, oo_before = ii.copy(deep=True), oo.copy(deep=True)
    labels, x, provenance, _ = legacy_candidates(ii, oo, CUTOFF)
    pd.testing.assert_frame_equal(ii, ii_before)
    pd.testing.assert_frame_equal(oo, oo_before)
    assert len(labels) == labels.episode_id.nunique() == 2
    assert labels.candidate_eligible.all()
    assert sorted(labels.event_type.astype(int)) == [1, 2]
    assert labels.split.eq('quarantined').all()
    assert set(x.episode_id) == set(labels.episode_id)
    assert provenance.source_intake_row.tolist() == [0, 1]


def test_exact_duplicate_intake_keeps_raw_row_provenance_without_duplicate_episode():
    ii = pd.DataFrame([intake(), intake()])
    labels, _, provenance, _ = legacy_candidates(ii, pd.DataFrame([outcome()]), CUTOFF)
    assert len(labels) == labels.episode_id.nunique() == 1
    assert len(provenance) == 2
    assert provenance.source_intake_row.tolist() == [0, 1]
    assert provenance.exact_duplicate_intake_record.tolist() == [False, True]


def test_conflicting_duplicate_intake_is_not_an_eligible_episode():
    conflicting = intake()
    conflicting['breed'] = 'Different breed'
    labels, _, provenance, _ = legacy_candidates(
        pd.DataFrame([intake(), conflicting]), pd.DataFrame([outcome()]), CUTOFF)
    assert not labels.candidate_eligible.any()
    assert not labels.episode_id.duplicated().any()
    assert len(provenance) == 2


@pytest.mark.parametrize('kind', ['Rto-Adopt', 'Unreviewed outcome'])
def test_ambiguous_or_unknown_outcome_never_enters_training_candidates(kind):
    labels, _, _, _ = legacy_candidates(
        pd.DataFrame([intake()]), pd.DataFrame([outcome(kind=kind)]), CUTOFF)
    assert not labels.candidate_eligible.any()
    assert labels.event_type.dropna().isin([1, 2]).all()
    assert not labels.event_type.eq(0).any()


def test_unmatched_legacy_is_not_converted_to_an_administrative_censor():
    labels, _, _, _ = legacy_candidates(
        pd.DataFrame([intake()]), pd.DataFrame([outcome('A999999')]), CUTOFF)
    assert not labels.candidate_eligible.any()
    assert labels.event_type.isna().all()
    assert labels.time.isna().all()


@pytest.mark.parametrize('changes', [dict(animal_type='Bird'),
                                    dict(intake_type='Euthanasia Request'),
                                    dict(intake_condition='DOA')])
def test_identity_review_cannot_resurrect_a_cohort_ineligible_intake(changes):
    labels, _, _, _ = legacy_candidates(pd.DataFrame([intake(**changes)]),
                                       pd.DataFrame([outcome()]), CUTOFF)
    assert not labels.candidate_eligible.any()
    reviewed, _ = apply_identity_review(labels, pd.DataFrame([current()]),
                                       pd.DataFrame([review()]))
    assert not reviewed.split.eq('train').any()


@pytest.mark.parametrize('when', ['2026-01-01T00:00:00', '2026-01-02T10:00:00'])
def test_exit_at_or_after_training_boundary_is_not_eligible(when):
    labels, _, _, _ = legacy_candidates(
        pd.DataFrame([intake(at='2025-12-30T10:00:00')]),
        pd.DataFrame([outcome(at=when)]), CUTOFF)
    assert not labels.candidate_eligible.any()
    assert not labels.split.eq('train').any()


def test_short_observed_exit_uses_existing_half_day_floor():
    labels, _, _, _ = legacy_candidates(pd.DataFrame([intake()]),
        pd.DataFrame([outcome(at='2024-01-01T11:00:00')]), CUTOFF)
    assert labels.candidate_eligible.all()
    assert labels.time.tolist() == [.5]
    assert labels.actual_duration_days.iloc[0] == pytest.approx(1/24)


def test_offset_clock_or_negative_order_is_not_an_eligible_event():
    for exit_at in ['2024-01-03T10:00:00-06:00', '2023-12-31T10:00:00']:
        labels, _, _, _ = legacy_candidates(pd.DataFrame([intake()]),
            pd.DataFrame([outcome(at=exit_at)]), CUTOFF)
        assert not labels.candidate_eligible.any()


def test_missing_crosswalk_fails_closed_even_when_raw_id_namespaces_are_disjoint():
    legacy, present = pd.DataFrame([candidate()]), pd.DataFrame([current()])
    before_legacy, before_current = legacy.copy(deep=True), present.copy(deep=True)
    result, _ = apply_identity_review(legacy, present)
    assert result.split.eq('quarantined').all()
    assert result.exclusion_reason.eq('identity_unverified').all()
    assert result.animal_id.tolist() == legacy.animal_id.tolist()
    pd.testing.assert_frame_equal(legacy, before_legacy)
    pd.testing.assert_frame_equal(present, before_current)


@pytest.mark.parametrize('split', ['validation', 'test'])
def test_reviewed_match_to_a_frozen_evaluation_animal_is_quarantined(split):
    result, _ = apply_identity_review(pd.DataFrame([candidate()]),
        pd.DataFrame([current(split=split)]), pd.DataFrame([review(target='10001', status='matched')]))
    assert not result.split.eq('train').any()
    assert result.canonical_animal_id.tolist() == ['10001']
    assert result.animal_id.tolist() == ['A000001']
    assert result.raw_animal_id.tolist() == ['A000001']


def test_only_explicitly_reviewed_safe_rows_can_enter_train():
    legacy = pd.DataFrame([candidate(), candidate('A000002')])
    crosswalk = pd.DataFrame([review()])
    before = crosswalk.copy(deep=True)
    result, _ = apply_identity_review(legacy, pd.DataFrame([current()]), crosswalk)
    by_id = result.set_index('animal_id')
    assert by_id.at['A000001', 'split'] == 'train'
    assert by_id.at['A000002', 'split'] == 'quarantined'
    assert result.raw_animal_id.tolist() == legacy.animal_id.tolist()
    pd.testing.assert_frame_equal(crosswalk, before)


@pytest.mark.parametrize('change', ['same_episode', 'different_cause', 'overlapping_interval'])
def test_authoritatively_matched_cross_source_duplicate_or_conflict_is_not_trained(change):
    old = candidate()
    recent = current(start=old['prediction_time'], end=old['outcome_time'])
    if change == 'different_cause':
        recent['event_type'], recent['event_cause_snapshot'] = 2, 'other_exit'
    if change == 'overlapping_interval':
        recent['prediction_time'] = '2024-01-02T10:00:00-06:00'
        recent['outcome_time'] = '2024-01-05T10:00:00-06:00'
    result, _ = apply_identity_review(pd.DataFrame([old]), pd.DataFrame([recent]),
                                     pd.DataFrame([review(target='10001', status='matched')]))
    assert result.split.eq('quarantined').all()
    assert result.identity_exclusion_reason.ne('').all()


def test_multiple_legacy_ids_cannot_create_overlapping_canonical_train_episodes():
    rows = [candidate(), candidate('A000002', start='2024-01-02T10:00:00-06:00',
                                   end='2024-01-04T10:00:00-06:00')]
    table = pd.DataFrame([review(animal=r['animal_id'], target='10001', status='matched') for r in rows])
    result, _ = apply_identity_review(pd.DataFrame(rows), pd.DataFrame([current()]), table)
    assert not result.split.eq('train').any()


@pytest.mark.parametrize('field,value', [
    ('candidate_eligible', 'False'), ('event_type', 0), ('event_type', 3),
    ('time', 0.), ('time', np.inf), ('outcome_time', '2023-12-31T10:00:00-06:00'),
])
def test_identity_review_rejects_malformed_candidate_contract(field, value):
    row = candidate()
    row[field] = value
    with pytest.raises(ValueError):
        apply_identity_review(pd.DataFrame([row]), pd.DataFrame([current()]),
                              pd.DataFrame([review()]))


@pytest.mark.parametrize('which', ['legacy', 'current'])
def test_identity_review_rejects_duplicate_episode_identifiers(which):
    legacy, present = pd.DataFrame([candidate()]), pd.DataFrame([current()])
    if which == 'legacy':
        legacy = pd.concat([legacy, legacy], ignore_index=True)
    else:
        present = pd.concat([present, present], ignore_index=True)
    with pytest.raises(ValueError):
        apply_identity_review(legacy, present)


def test_matched_current_unknown_timeline_fails_closed():
    recent = current()
    recent['prediction_time'] = 'unknown clock'
    result, _ = apply_identity_review(pd.DataFrame([candidate()]), pd.DataFrame([recent]),
                                     pd.DataFrame([review(target='10001', status='matched')]))
    assert not result.split.eq('train').any()


def test_reviewed_no_match_cannot_contradict_an_existing_current_identifier():
    with pytest.raises(ValueError):
        apply_identity_review(pd.DataFrame([candidate(animal='10001')]),
                              pd.DataFrame([current()]),
                              pd.DataFrame([review(animal='10001')]))


@pytest.mark.parametrize('table', [
    [review(), review()],
    [review(status='guessed')],
    [review(target='', status='matched')],
    [review(target='not-present', status='matched')],
    [review(target='10001', status='reviewed_no_current_match')],
])
def test_inconsistent_or_unverified_crosswalk_is_rejected(table):
    with pytest.raises(ValueError):
        apply_identity_review(pd.DataFrame([candidate()]), pd.DataFrame([current()]), pd.DataFrame(table))


def test_outcome_only_current_history_is_quarantine_reference_not_new_labels():
    master = pd.DataFrame([current()])
    raw = pd.DataFrame([
        dict(animal_id='10001', intake_date='2025-06-01T10:00:00',
             outcome_date='2025-06-03T10:00:00', outcome_status='Adopted'),
        dict(animal_id='10001', intake_date='2024-01-01T10:00:00',
             outcome_date='2024-01-03T10:00:00', outcome_status='Reclaimed')])
    before = master.copy(deep=True)
    reference, history = identity_reference(master, raw)
    pd.testing.assert_frame_equal(master, before)
    assert len(history) == 1 and len(reference) == len(master)+1
    assert history.split.eq('excluded').all()
    assert history.reference_only_not_new_label.all()
    result, _ = apply_identity_review(pd.DataFrame([candidate()]), reference,
                                     pd.DataFrame([review(target='10001', status='matched')]))
    assert not result.split.eq('train').any()


def test_frozen_loader_retains_exact_episode_order_and_rejects_reset_permutation(tmp_path):
    source = tmp_path/'frozen'
    expected = frozen_fixture(source)
    _, _, actual = load_frozen(source)
    for split in expected:
        assert actual[split].episode_id.tolist() == expected[split].episode_id.tolist()
    frame = pd.read_csv(source/'labels_validation.csv').iloc[::-1].reset_index(drop=True)
    frame.to_csv(source/'labels_validation.csv', index=False)
    with pytest.raises(ValueError):
        load_frozen(source)


@pytest.mark.parametrize('corruption', ['changed_label', 'wrong_matrix_rows'])
def test_frozen_eval_rejects_label_mutation_or_matrix_row_mismatch(tmp_path, corruption):
    source, output = tmp_path/'frozen', tmp_path/'new'
    frames = frozen_fixture(source)
    output.mkdir()
    for split in ('validation', 'test'):
        (output/f'labels_{split}.csv').write_bytes((source/f'labels_{split}.csv').read_bytes())
        sparse.save_npz(output/f'X_{split}.npz', sparse.csr_matrix((len(frames[split]), 4)))
    verify_frozen_eval(source, output)
    if corruption == 'changed_label':
        frame = pd.read_csv(output/'labels_validation.csv')
        frame.loc[0, 'time'] = 9.
        frame.to_csv(output/'labels_validation.csv', index=False)
    else:
        sparse.save_npz(output/'X_validation.npz', sparse.csr_matrix((1, 4)))
    with pytest.raises(ValueError):
        verify_frozen_eval(source, output)


def test_sparse_export_is_bitwise_repeatable_and_reads_back_the_same_values(tmp_path):
    values = np.array([[0., 1., 2.], [3., 0., 4.]])
    first, second = tmp_path/'first.npz', tmp_path/'second.npz'
    deterministic_sparse_npz(first, values)
    deterministic_sparse_npz(second, values.copy())
    assert first.read_bytes() == second.read_bytes()
    np.testing.assert_array_equal(sparse.load_npz(first).toarray(), values)
    with pytest.raises((FileExistsError, ValueError)):
        deterministic_sparse_npz(first, values)


@pytest.mark.parametrize('corruption', ['duplicate_episode', 'cross_split_animal', 'invalid_event', 'nonfinite_time', 'zero_time'])
def test_active_label_guard_rejects_invalid_training_or_evaluation_rows(corruption):
    frame = pd.DataFrame([dict(episode_id='t', animal_id='A', split='train', event_type=1, time=2.),
                          dict(episode_id='v', animal_id='B', split='validation', event_type=0, time=3.)])
    if corruption == 'duplicate_episode':
        frame.loc[1, 'episode_id'] = 't'
    elif corruption == 'cross_split_animal':
        frame.loc[1, 'animal_id'] = 'A'
    elif corruption == 'invalid_event':
        frame.loc[1, 'event_type'] = 3
    elif corruption == 'nonfinite_time':
        frame.loc[1, 'time'] = np.inf
    else:
        frame.loc[1, 'time'] = 0.
    with pytest.raises(ValueError):
        verify_active_labels(frame)


def test_transformer_statistics_and_categories_use_train_only():
    frame = features(['t0', 't1', 't2', 'v', 'z'], [10., np.nan, 30., 1e8, 1e9])
    frame.loc[3:, 'intake_type'] = 'FUTURE_ONLY_CATEGORY'
    labels = pd.DataFrame(dict(episode_id=frame.episode_id, animal_id=['A','B','C','D','E'],
                               split=['train','train','train','validation','test']))
    before = frame.copy(deep=True)
    processor, matrices = fit_competing_preprocessor(frame, labels)
    pd.testing.assert_frame_equal(frame, before)
    age = processor.named_transformers_['age']
    assert age.named_steps['impute'].statistics_[0] == pytest.approx(20.)
    assert age.named_steps['scale'].mean_[0] == pytest.approx(np.log1p([10.,20.,30.]).mean())
    categories = processor.named_transformers_['cat'].named_steps['encode'].categories_
    assert all('FUTURE_ONLY_CATEGORY' not in values for values in categories)
    assert {name: values.shape[0] for name, values in matrices.items()} == {'train':3,'validation':1,'test':1}


def test_timing_log_cannot_overwrite_raw_or_frozen_input_before_config_parsing(tmp_path):
    raw, frozen, output = tmp_path/'raw', tmp_path/'frozen', tmp_path/'output'
    raw.mkdir()
    frozen.mkdir()
    for destination in (raw/'wter-evkm.json', frozen/'labels_validation.csv'):
        sentinel = b'original immutable input bytes\n'
        destination.write_bytes(sentinel)
        with pytest.raises(ValueError):
            export_review(raw, frozen, output, config={}, log=destination)
        assert destination.read_bytes() == sentinel
        assert not output.exists()


def test_timing_log_preserves_existing_external_log_and_rejects_output_tree(tmp_path):
    raw, frozen, output = tmp_path/'raw', tmp_path/'frozen', tmp_path/'output'
    old_log = tmp_path/'previous-run.json'
    sentinel = b'preserve previous execution evidence\n'
    old_log.write_bytes(sentinel)
    with pytest.raises(ValueError):
        export_review(raw, frozen, output, config={}, log=old_log)
    assert old_log.read_bytes() == sentinel
    assert not output.exists()
    with pytest.raises(ValueError):
        export_review(raw, frozen, output, config={}, log=output/'timing.json')
    assert not output.exists()
