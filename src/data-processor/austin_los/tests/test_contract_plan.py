"""Synthetic source-censor, frozen-evaluation and prepared C export contracts."""
from copy import deepcopy
import hashlib
import json

import joblib
import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from los_cox_data.contract_merge import (
    compare_feature_schema, derive_cutoff_variant, prepare_plan, source_censor_labels,
)
from los_cox_data.export_competing_arrays import export_prepared_arrays
from los_cox_data.export_merged_competing import LABEL_COLUMNS
from los_cox_data.furcast_data import AAC_FEATURES, CURRENT_CUTOFFS


EOD = '2025-05-05T23:59:59.999999999-05:00'
MIDNIGHT = '2025-05-05T00:00:00-05:00'


def raw_legacy():
    records = []
    for ep, animal, clock, event in [
        ('legacy:observed', 'A000001', '2024-01-01T12:00:00-06:00', True),
        ('legacy:unmatched', 'A000002', '2014-01-01T12:00:00-06:00', False),
    ]:
        records.append(dict(episode_id=ep, source_dataset='austin_legacy', animal_id=animal,
                            raw_animal_id=animal, source_animal_key='legacy_' + animal,
                            prediction_time=clock,
                            outcome_time='2024-01-02T12:00:00-06:00' if event else pd.NaT,
                            observed_outcome_time='2024-01-02T12:00:00-06:00' if event else pd.NaT,
                            event_cause='adoption' if event else 'censored_at_legacy_cutoff',
                            duration_days=1. if event else np.nan, cohort_eligible=True,
                            status='paired' if event else 'contract_unmatched_censor_assumption',
                            contract_censor_assumption=not event, next_intake=pd.NaT,
                            censor_crosses_next_intake=False, legacy_observation_cutoff=EOD))
    return pd.DataFrame(records)


def feature(ep, age, month=5, species='Dog'):
    return dict(episode_id=ep, species=species, intake_type='Stray', intake_condition='Normal',
                sex_at_intake='Male', breed_at_intake='Unknown', color_at_intake='Unknown',
                age_days_approx=age, intake_month=month)


def current_bundle():
    rows = []
    inputs = [
        ('c:may5', '001', '2025-05-05T12:00:00-05:00', 'train', 2.),
        ('c:other', '002', '2025-06-01T12:00:00-05:00', 'train', 10.),
        ('c:val2', '004', '2026-02-01T12:00:00-06:00', 'validation', 10000.),
        ('c:val1', '003', '2026-01-02T12:00:00-06:00', 'validation', 20000.),
        ('c:test', '005', '2026-07-02T12:00:00-05:00', 'test', 30000.),
    ]
    features = []
    for ep, animal, clock, split, age in inputs:
        rows.append(dict(episode_id=ep, source_dataset='austin_current', animal_id=animal,
                         prediction_time=clock, censor_cutoff=CURRENT_CUTOFFS[split], event_type=1,
                         time=1., event_cause_snapshot='adoption', duration_days_snapshot=1., split=split))
        month = pd.Timestamp(clock).month
        features.append(feature(ep, age, month, 'Cat' if split != 'train' else 'Dog'))
    master = pd.DataFrame(rows)
    frames = {}
    for split in ['train', 'validation', 'test']:
        frame = master.loc[master.split.eq(split), [c for c in LABEL_COLUMNS if c != 'matrix_row']].reset_index(drop=True)
        frame['matrix_row'] = np.arange(len(frame))
        frames[split] = frame[LABEL_COLUMNS]
    # Features deliberately have a different physical order from frozen labels.
    return pd.DataFrame(features).iloc[::-1].reset_index(drop=True), master, frames


def plan(policy='retain_pending'):
    current_features, current_master, frames = current_bundle()
    legacy, _ = source_censor_labels(raw_legacy(), EOD)
    features = pd.DataFrame([feature('legacy:unmatched', 30., 1), feature('legacy:observed', 20., 1)])
    return prepare_plan(current_features, current_master, frames, legacy, features,
                        migration_policy=policy)


def test_source_censor_is_may5_not_current_2026_train_C_and_preserves_inputs():
    raw = raw_legacy()
    before, cutoffs_before = deepcopy(raw), deepcopy(CURRENT_CUTOFFS)
    labels, _ = source_censor_labels(raw, EOD)
    assert labels.split.tolist() == ['train', 'train']
    assert labels.event_type.tolist() == [1, 0]
    assert labels.animal_id.tolist() == ['legacy_A000001', 'legacy_A000002']
    assert labels.raw_animal_id.tolist() == ['A000001', 'A000002']
    assert pd.to_datetime(labels.censor_cutoff, utc=True).eq(pd.Timestamp(EOD).tz_convert('UTC')).all()
    expected = (pd.Timestamp(EOD) - pd.Timestamp(raw.prediction_time.iloc[1])).total_seconds() / 86400
    assert labels.time.iloc[1] == pytest.approx(expected)
    assert labels.event_cause_snapshot.iloc[1] == 'unresolved'
    assert bool(labels.contract_censor_assumption.iloc[1])
    pd.testing.assert_frame_equal(raw, before)
    assert CURRENT_CUTOFFS == cutoffs_before


def test_clock_variant_uses_observed_timestamp_and_does_not_leak_future_cause():
    raw = raw_legacy()
    raw.loc[0, 'prediction_time'] = '2025-05-04T12:00:00-05:00'
    raw.loc[0, 'outcome_time'] = '2025-05-05T18:00:00-05:00'
    raw.loc[0, 'observed_outcome_time'] = '2025-05-05T18:00:00-05:00'
    raw.loc[0, 'duration_days'] = 1.25
    # A second real toy adoption supplies the unchanged historical helper's
    # adoption-LOS diagnostic. No synthetic anchor is added inside production.
    raw.loc[1, ['outcome_time', 'observed_outcome_time', 'event_cause',
                'duration_days', 'status', 'contract_censor_assumption']] = [
        '2014-01-02T12:00:00-06:00', '2014-01-02T12:00:00-06:00', 'adoption', 1., 'paired', False]
    original = deepcopy(raw)
    variant = derive_cutoff_variant(raw, MIDNIGHT)
    labels, _ = source_censor_labels(variant, MIDNIGHT)
    assert labels.event_type.tolist() == [0, 1]
    assert labels.time.iloc[0] == .5
    assert labels.event_cause_snapshot.iloc[0] == 'unresolved'
    assert pd.isna(labels.outcome_time.iloc[0])
    assert bool(labels.contract_censor_assumption.iloc[0])
    pd.testing.assert_frame_equal(raw, original)


def test_no_adoption_los_cannot_invent_a_p99_anchor_for_existing_helper():
    raw = raw_legacy().iloc[[1]].copy().reset_index(drop=True)
    with pytest.raises(ValueError):
        source_censor_labels(raw, EOD)


def test_source_censor_keeps_true_short_duration_and_only_floors_training_time():
    raw = raw_legacy().iloc[[0]].copy()
    raw.loc[:, 'outcome_time'] = '2024-01-01T13:00:00-06:00'
    raw.loc[:, 'observed_outcome_time'] = '2024-01-01T13:00:00-06:00'
    raw.loc[:, 'duration_days'] = 1 / 24
    labels, _ = source_censor_labels(raw, EOD)
    assert labels.event_type.tolist() == [1]
    assert labels.time.tolist() == [.5]
    assert labels.duration_days_snapshot.iloc[0] == pytest.approx(1 / 24)


@pytest.mark.parametrize('bad', ['negative_los', 'legacy_in_evaluation'])
def test_source_censor_rejects_invalid_time_or_legacy_eval_assignment(bad):
    raw = raw_legacy()
    if bad == 'negative_los':
        raw.loc[0, 'outcome_time'] = '2023-12-31T12:00:00-06:00'
    else:
        raw.loc[0, 'prediction_time'] = '2026-02-01T12:00:00-06:00'
    with pytest.raises(ValueError):
        source_censor_labels(raw, EOD)


def test_clock_variant_cannot_extend_cached_window_or_unlock_bad_timeline():
    raw = raw_legacy()
    with pytest.raises(ValueError, match='extend'):
        derive_cutoff_variant(raw, '2025-05-06T12:00:00-05:00')
    raw.loc[0, 'status'] = 'quarantine_timeline'
    raw.loc[0, 'observed_outcome_time'] = '2025-05-05T18:00:00-05:00'
    variant = derive_cutoff_variant(raw, MIDNIGHT)
    assert variant.status.iloc[0] == 'quarantine_timeline'


def test_plan_preserves_frozen_evaluation_membership_labels_and_physical_order():
    cf, cm, frozen = current_bundle()
    before = deepcopy((cf, cm, frozen))
    legacy, _ = source_censor_labels(raw_legacy(), EOD)
    lf = pd.DataFrame([feature('legacy:unmatched', 30., 1), feature('legacy:observed', 20., 1)])
    features, master, frames, report = prepare_plan(cf, cm, frozen, legacy, lf, migration_policy='retain_pending')
    for split in ['validation', 'test']:
        pd.testing.assert_frame_equal(frames[split], frozen[split])
        assert not frames[split].animal_id.str.startswith('legacy_').any()
    assert frames['train'].episode_id.iloc[:2].tolist() == frozen['train'].episode_id.tolist()
    assert set(frames['train'].episode_id) == {'c:may5', 'c:other', 'legacy:observed', 'legacy:unmatched'}
    assert frames['validation'].episode_id.tolist() == ['c:val2', 'c:val1']
    assert set(features.episode_id) == set(master.episode_id)
    active = pd.concat([f.assign(split=s) for s, f in frames.items()])
    assert not (active.groupby('animal_id').split.nunique() > 1).any()
    assert not active.episode_id.duplicated().any()
    for i in [0, 1]:
        pd.testing.assert_frame_equal((cf, cm)[i], before[i])
    for split in frozen:
        pd.testing.assert_frame_equal(frozen[split], before[2][split])
    assert report['split_counts'] == {'train': 4, 'validation': 2, 'test': 1}
    assert report['train_origin_event_counts'] == {
        'current': {'rows': 2, 'events': {'1': 2}},
        'legacy': {'rows': 2, 'events': {'1': 1, '0': 1}},
    }
    assert report['removed_current_train_rows'] == 0
    assert report['cross_system_same_animal_identifiable'] is False


def test_migration_candidate_policy_drops_only_may5_current_train():
    features, master, frames, report = plan('exclude_current_train_may5')
    assert 'c:may5' not in set(frames['train'].episode_id)
    assert 'c:other' in set(frames['train'].episode_id)
    assert {'legacy:observed', 'legacy:unmatched'}.issubset(set(frames['train'].episode_id))
    _, _, frozen = current_bundle()
    for split in ['validation', 'test']:
        pd.testing.assert_frame_equal(frames[split], frozen[split])
    assert master.set_index('episode_id').loc['c:may5', 'split'] == 'excluded'
    assert report['removed_current_train_rows'] == 1
    assert report['train_origin_event_counts']['current']['rows'] == 1
    assert report['train_origin_event_counts']['legacy']['rows'] == 2


def test_unknown_migration_policy_fails_closed():
    with pytest.raises(ValueError):
        plan('silently_drop_all_migration_animals')


@pytest.mark.parametrize('old,new', [(['x', 'y'], ['x', 'y']), (['x', 'y'], ['y', 'x']), (['x', 'y'], ['x', 'y', 'z'])])
def test_feature_schema_comparison_records_order_and_dimension(old, new):
    report = compare_feature_schema(old, new)
    assert report['baseline_columns'] == len(old)
    assert report['combined_columns'] == len(new)
    assert report['exact_names_and_order_equal'] == (old == new)
    assert report['added_columns'] == sorted(set(new) - set(old))
    assert report['removed_columns'] == sorted(set(old) - set(new))
    assert report['same_name_at_same_position'] == sum(a == b for a, b in zip(old, new))
    # The full report must distinguish all three states; 86==86 alone is not a
    # compatible ordered feature contract.
    assert report != compare_feature_schema(old, ['unrelated'])
    if old != new:
        assert report != compare_feature_schema(old, old)


def freeze(directory, frames):
    directory.mkdir()
    for split in ['validation', 'test']:
        # Non-default line endings are retained by the physical-byte contract.
        frames[split].to_csv(directory / f'labels_{split}.csv', index=False, lineterminator='\r\n')


def test_prepared_export_real_train_only_fit_frozen_bytes_row_order_and_repro(tmp_path):
    features, master, frames, _ = plan()
    frozen = tmp_path / 'frozen'
    freeze(frozen, frames)
    outputs = []
    for name in ['one', 'two']:
        out = tmp_path / name
        report = export_prepared_arrays(features, master, frames, out, frozen_dir=frozen,
                                        audit_extra={'release_ready': False, 'synthetic': True})
        assert len(list(out.iterdir())) == 11
        assert report['model_training_executed'] is False
        assert report['new_preprocessor_requires_new_model'] is True
        assert report['fit_episode_count'] == 4
        processor = joblib.load(out / 'train_fitted_preprocessor.joblib')
        assert processor.named_transformers_['age'].named_steps['impute'].statistics_[0] == 15.
        # Cat occurs in evaluation only and must not be fitted into vocabulary.
        assert processor.named_transformers_['cat'].named_steps['encode'].categories_[0].tolist() == ['Dog']
        names = json.loads((out / 'feature_names.json').read_text())
        for split in ['train', 'validation', 'test']:
            matrix = sparse.load_npz(out / f'X_{split}.npz')
            assert matrix.shape == (len(frames[split]), len(names))
            assert np.isfinite(matrix.data).all()
        for split in ['validation', 'test']:
            assert (out / f'labels_{split}.csv').read_bytes() == (frozen / f'labels_{split}.csv').read_bytes()
        outputs.append({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()})
    assert outputs[0] == outputs[1]


def test_prepared_export_rejects_master_frame_label_disagreement(tmp_path):
    features, master, frames, _ = plan()
    frozen = tmp_path / 'frozen'
    freeze(frozen, frames)
    master.loc[master.episode_id.eq('c:other'), 'time'] = 123.
    with pytest.raises((ValueError, AssertionError)):
        export_prepared_arrays(features, master, frames, tmp_path / 'out', frozen_dir=frozen, audit_extra={})
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('bad', ['existing', 'overlap', 'feature_label_leak'])
def test_prepared_export_protects_output_and_feature_allowlist(tmp_path, bad):
    features, master, frames, _ = plan()
    frozen = tmp_path / 'frozen'
    freeze(frozen, frames)
    out = tmp_path / 'out'
    if bad == 'existing':
        out.mkdir()
    elif bad == 'overlap':
        out = frozen / 'out'
    else:
        features['outcome_type'] = 'Adoption'
    with pytest.raises(ValueError):
        export_prepared_arrays(features, master, frames, out, frozen_dir=frozen, audit_extra={})
