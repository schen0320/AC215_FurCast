"""Synthetic-only B→paired-C export contracts; no real identity reviews.

Every identity decision and fitted transformer here belongs to pytest temporary
toy tables. No real animal data, prediction model, or GCS resource is used.
"""
from copy import deepcopy
import csv
import io
import json

import joblib
import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from los_cox_data import export_clean_competing as exporter
from los_cox_data.export_merged_competing import (
    LABEL_COLUMNS, MS2_COMMIT, deterministic_sparse_npz, sha256,
)
from los_cox_data.furcast_data import AAC_FEATURES, CURRENT_CUTOFFS
from los_cox_data.train_only_preprocessing import fit_competing_preprocessor


def _json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def _fingerprint(path):
    return {'size': path.stat().st_size, 'sha256': sha256(path)}


def _config(case):
    return {'schema_version': 1, 'source_ms2_commit': MS2_COMMIT, 'inputs': {
        'legacy': {p.name: _fingerprint(p) for p in case['legacy'].iterdir()},
        'frozen': {p.name: _fingerprint(p) for p in case['frozen'].iterdir()},
        'history': _fingerprint(case['history']),
    }}


def _features(episode, age, month, legacy=False):
    return dict(episode_id=episode, species='Dog', intake_type='Stray',
                intake_condition='Normal', sex_at_intake='Male',
                breed_at_intake='__MISSING__' if legacy else 'Current Breed',
                color_at_intake='__MISSING__' if legacy else 'Black',
                age_days_approx=float(age), intake_month=month)


@pytest.fixture
def clean_case(tmp_path):
    legacy, frozen, reference = (tmp_path / name for name in ('legacy-B', 'frozen-current-C', 'reference'))
    legacy.mkdir(); frozen.mkdir(); reference.mkdir()
    rows, features, frames = [], [], {}
    for split, animal, start, duration, age in [
        ('train', '1001', '2025-08-01T12:00:00-05:00', 2, 10),
        ('validation', '2002', '2026-03-01T12:00:00-06:00', 3, 1000),
        ('test', '3003', '2026-08-01T12:00:00-05:00', 4, 2000),
    ]:
        end = (pd.Timestamp(start) + pd.Timedelta(days=duration)).isoformat()
        episode = f'current:{split}'
        row = dict(episode_id=episode, source_dataset='austin_current', animal_id=animal,
                   species='Dog', prediction_time=start, outcome_time=end,
                   snapshot_cutoff=CURRENT_CUTOFFS['test'], duration_days_snapshot=float(duration),
                   followup_candidate_days=200.0, event_observed=True,
                   event_cause_snapshot='adoption', outcome_type='Adopted', status='paired',
                   cohort_eligible=True, split=split, split_exclusion_reason='', event_type=1,
                   time=float(duration), censor_cutoff=CURRENT_CUTOFFS[split])
        rows.append(row)
        features.append(_features(episode, age, pd.Timestamp(start).month))
        frame = pd.DataFrame([{**row, 'matrix_row': 0}])[LABEL_COLUMNS]
        frame.to_csv(frozen / f'labels_{split}.csv', index=False)
        frames[split] = frame
    current_features, current_labels = pd.DataFrame(features), pd.DataFrame(rows)
    current_features.to_csv(frozen / 'intake_features.csv', index=False)
    current_labels.to_csv(frozen / 'labels_and_splits.csv', index=False)
    # Prepare a valid existing *synthetic* C source before gate spies are set.
    old_processor, old_matrices = fit_competing_preprocessor(current_features, current_labels)
    for split in frames:
        deterministic_sparse_npz(frozen / f'X_{split}.npz', old_matrices[split])
    joblib.dump(old_processor, frozen / 'train_fitted_preprocessor.joblib', compress=0)
    _json(frozen / 'feature_names.json', old_processor.get_feature_names_out().tolist())
    _json(frozen / 'audit.json', {'synthetic_fixture_only': True,
                                 'matrix_shapes': {s: list(m.shape) for s, m in old_matrices.items()}})
    legacy_rows, legacy_features = [], []
    for k, duration in enumerate((2, 4, 6), start=1):
        start = f'2024-0{k}-01T12:00:00-06:00'
        episode = f'legacy:{k}'
        legacy_rows.append(dict(episode_id=episode, animal_id=f'A{k:06d}',
            source_dataset='austin_legacy', prediction_time=start,
            outcome_time=(pd.Timestamp(start) + pd.Timedelta(days=duration)).isoformat(),
            censor_cutoff=(pd.Timestamp(start) + pd.Timedelta(days=duration)).isoformat(),
            event_type=1, time=float(duration), event_cause_snapshot='adoption',
            duration_days_snapshot=float(duration), status='paired', cohort_eligible=True,
            split='unassigned', split_exclusion_reason='synthetic independent B fixture'))
        legacy_features.append(_features(episode, 20 + 10 * k, k, legacy=True))
    pd.DataFrame(legacy_rows).to_csv(legacy / 'labels_and_splits.csv', index=False)
    pd.DataFrame(legacy_features).to_csv(legacy / 'intake_features.csv', index=False)
    pd.DataFrame([{'episode_id': row['episode_id'], 'raw_animal_id': row['animal_id'],
                   'source_dataset': 'austin_legacy', 'source_intake_row': k,
                   'source_intake_file': 'synthetic-legacy.json', 'source_outcome_rows': str(k)}
                  for k, row in enumerate(legacy_rows)]).to_csv(legacy / 'episode_provenance.csv', index=False)
    _json(legacy / 'schema.json', {'dataset_version': 'austin_legacy_schema_v1',
        'layer': 'B_cleaned_features_and_competing_labels', 'synthetic_fixture_only': True,
        'identity_evidence': {'verified_cross_source_identity': False}})
    _json(legacy / 'audit.json', {'synthetic_fixture_only': True, 'exported_episode_rows': 3,
                                'formal_train_added': 0, 'matrices_or_preprocessor_created': False})
    history = reference / 'current_history_links.csv'
    pd.DataFrame(columns=['episode_id', 'animal_id', 'prediction_time', 'outcome_time',
                          'split', 'reference_only_not_new_label']).to_csv(history, index=False)
    case = {'legacy': legacy, 'frozen': frozen, 'history': history,
            'out': tmp_path / 'new-C', 'tmp': tmp_path}
    case['config'] = _config(case)
    return case


def _identity(case, rows=None, crlf=True):
    directory = case['tmp'] / 'provided-identity'
    directory.mkdir(exist_ok=True)
    links, evidence = directory / 'links.csv', directory / 'evidence.json'
    payload = io.StringIO(newline='')
    writer = csv.writer(payload, lineterminator='\r\n' if crlf else '\n', quoting=csv.QUOTE_ALL)
    writer.writerow(['legacy_animal_id', 'current_animal_id', 'status'])
    writer.writerows(rows if rows is not None else [
        ('A000001', '', 'reviewed_no_current_match'), ('A000002', '2002', 'matched')])
    links.write_bytes(payload.getvalue().encode())
    _json(evidence, {'identity_links_sha256': sha256(links),
        'basis': 'Synthetic pytest identity fixture only; not a real animal review',
        'reference': 'synthetic:test_clean_competing_export'})
    return links, evidence


def _run(case, **kwargs):
    return exporter.export_training_bundle(case['legacy'], case['frozen'], case['history'],
        case['out'], config=case['config'], **kwargs)


def _forbid_fit(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Exporter fit before a nonempty approved legacy train gate')
    monkeypatch.setattr(exporter, 'fit_competing_preprocessor', forbidden)


def test_no_identity_stops_before_fit_without_C_or_source_relabel(clean_case, monkeypatch):
    _forbid_fit(monkeypatch)
    before = _config(clean_case)
    result = _run(clean_case)
    assert result['status'] == 'needs_identity_rule'
    assert not result['training_ready'] and not result['preprocessor_fit_called']
    assert result['included_legacy_train'] == 0
    assert result['legacy_assignment_counts'] == {'unassigned': 3}
    assert not clean_case['out'].exists()
    assert _config(clean_case) == before
    assert pd.read_csv(clean_case['legacy'] / 'labels_and_splits.csv').split.eq('unassigned').all()


def test_partial_provided_review_fits_only_approved_train_and_preserves_eval(clean_case, monkeypatch):
    from los_cox import data_io
    links, evidence = _identity(clean_case)
    before, bindings = _config(clean_case), (data_io.SRC, data_io.FEATURES)
    original, fitted = exporter.fit_competing_preprocessor, []
    def spy(features, labels):
        train_ids = labels.loc[labels.split.eq('train'), 'episode_id'].tolist()
        assert train_ids == ['current:train', 'legacy:1']
        assert not {'legacy:2', 'legacy:3'} & set(features.episode_id)
        processor, matrices = original(features, labels)
        fitted.append(processor)
        return processor, matrices
    monkeypatch.setattr(exporter, 'fit_competing_preprocessor', spy)
    result = _run(clean_case, identity_links=links, identity_evidence=evidence)
    assert result['status'] == 'exported_legacy_training_bundle' and result['training_ready']
    assert result['included_legacy_train'] == 1 and result['fit_episode_count'] == 2
    assert len(fitted) == 1
    assert fitted[0].named_transformers_['age'].named_steps['impute'].statistics_[0] == 20.0
    assert (data_io.SRC, data_io.FEATURES) == bindings
    root = clean_case['out']
    for split in ('validation', 'test'):
        assert (root / f'labels_{split}.csv').read_bytes() == (clean_case['frozen'] / f'labels_{split}.csv').read_bytes()
    train = pd.read_csv(root / 'labels_train.csv', dtype={'animal_id': str})
    assert train.episode_id.tolist() == ['current:train', 'legacy:1']
    assert train.matrix_row.tolist() == [0, 1]
    assignment = pd.read_csv(root / 'legacy_assignment.csv', dtype=str, keep_default_na=False)
    assert assignment.loc[assignment.episode_id.eq('legacy:2'), 'split'].item() == 'unassigned'
    assert assignment.loc[assignment.episode_id.eq('legacy:3'), 'split'].item() == 'unassigned'
    assert (root / 'identity_links.csv').read_bytes() == links.read_bytes()  # CRLF and quotes preserved.
    recorded = json.loads((root / 'identity_evidence.json').read_text())
    assert recorded['identity_links_sha256'] == sha256(root / 'identity_links.csv')
    assert recorded['independent_identity_verification_performed_by_exporter'] is False
    names = json.loads((root / 'feature_names.json').read_text())
    assert not any('austin_current::' in name or 'austin_legacy::' in name for name in names)
    for split, count in [('train', 2), ('validation', 1), ('test', 1)]:
        matrix = sparse.load_npz(root / f'X_{split}.npz')
        assert matrix.shape == (count, len(names)) and np.isfinite(matrix.data).all()
    assert _config(clean_case) == before


def test_no_safe_review_stops_before_fit(clean_case, monkeypatch):
    _forbid_fit(monkeypatch)
    links, evidence = _identity(clean_case, [('A000001', '2002', 'matched'),
                                            ('A000002', '3003', 'matched')])
    result = _run(clean_case, identity_links=links, identity_evidence=evidence)
    assert result['status'] == 'no_safe_legacy_train'
    assert result['legacy_assignment_counts'] == {'unassigned': 3}
    assert not result['preprocessor_fit_called'] and not clean_case['out'].exists()


@pytest.mark.parametrize('supplied', ['links_only', 'evidence_only'])
def test_identity_files_must_be_a_pair(clean_case, monkeypatch, supplied):
    _forbid_fit(monkeypatch)
    links, evidence = _identity(clean_case)
    args = {'identity_links': links} if supplied == 'links_only' else {'identity_evidence': evidence}
    with pytest.raises(ValueError, match='together'):
        _run(clean_case, **args)
    assert not clean_case['out'].exists()


@pytest.mark.parametrize('changes', [{'identity_links_sha256': '0' * 64}, {'basis': ''},
                                      {'reference': '  '}, {'basis': True}])
def test_evidence_needs_bound_digest_and_meaningful_fields(clean_case, monkeypatch, changes):
    _forbid_fit(monkeypatch)
    links, evidence = _identity(clean_case)
    body = json.loads(evidence.read_text()); body.update(changes); _json(evidence, body)
    with pytest.raises(ValueError, match='SHA|basis|reference'):
        _run(clean_case, identity_links=links, identity_evidence=evidence)
    assert not clean_case['out'].exists()


@pytest.mark.parametrize('rows', [
    [(' A000001', '', 'reviewed_no_current_match')],
    [('A000001', '', 'reviewed_no_current_match ')],
    [('A000001', ' 1001', 'matched')],
    [('A000001', '', 'automatically_verified')],
    [('A000001', '', 'matched')],
    [('A000001', '1001', 'reviewed_no_current_match')],
    [('A000001', '', 'reviewed_no_current_match'), ('A000001', '1001', 'matched')],
    [('A999999', '', 'reviewed_no_current_match')],
    [('A000001', '9999', 'matched')],
])
def test_malformed_or_unnormalized_identity_claims_fail_closed(clean_case, monkeypatch, rows):
    _forbid_fit(monkeypatch)
    links, evidence = _identity(clean_case, rows)
    with pytest.raises(ValueError):
        _run(clean_case, identity_links=links, identity_evidence=evidence)
    assert not clean_case['out'].exists()


@pytest.mark.parametrize('mutation', ['source_hash', 'extra_file', 'history_hash', 'wrong_commit'])
def test_pinned_source_contract_checked_before_fit(clean_case, monkeypatch, mutation):
    _forbid_fit(monkeypatch)
    if mutation == 'source_hash':
        path = clean_case['frozen'] / 'labels_train.csv'; path.write_bytes(path.read_bytes() + b'\n')
    elif mutation == 'extra_file':
        (clean_case['legacy'] / 'unversioned.txt').write_text('unexpected')
    elif mutation == 'history_hash':
        clean_case['history'].write_bytes(clean_case['history'].read_bytes() + b'\n')
    else:
        clean_case['config']['source_ms2_commit'] = '0' * 40
    with pytest.raises(ValueError, match='SHA|inventory|commit'):
        _run(clean_case)
    assert not clean_case['out'].exists()


@pytest.mark.parametrize('mutation', ['after_cutoff', 'negative_exit', 'wrong_duration',
                                     'wrong_floor', 'censored', 'assigned', 'wrong_source', 'naive_time'])
def test_legacy_B_temporal_and_observation_contract_before_fit(clean_case, monkeypatch, mutation):
    _forbid_fit(monkeypatch)
    path = clean_case['legacy'] / 'labels_and_splits.csv'
    labels = pd.read_csv(path, dtype={'animal_id': str})
    if mutation == 'after_cutoff':
        labels.loc[0, 'prediction_time'] = '2026-01-02T12:00:00-06:00'
        labels.loc[0, 'outcome_time'] = '2026-01-04T12:00:00-06:00'
    elif mutation == 'negative_exit':
        labels.loc[0, 'outcome_time'] = '2023-12-31T12:00:00-06:00'
    elif mutation == 'wrong_duration':
        labels.loc[0, 'duration_days_snapshot'] = 9.0
    elif mutation == 'wrong_floor':
        labels.loc[0, 'time'] = 0.1
    elif mutation == 'censored':
        labels.loc[0, 'event_type'] = 0
    elif mutation == 'assigned':
        labels.loc[0, 'split'] = 'train'
    elif mutation == 'wrong_source':
        labels.loc[0, 'source_dataset'] = 'austin_current'
    else:
        labels.loc[0, 'prediction_time'] = '2024-01-01T12:00:00'
    labels.to_csv(path, index=False)
    clean_case['config'] = _config(clean_case)  # Reach semantic validation, not a checksum failure.
    with pytest.raises(ValueError):
        _run(clean_case)
    assert not clean_case['out'].exists()


@pytest.mark.parametrize('location', ['existing', 'nested_legacy', 'nested_frozen', 'nested_history'])
def test_existing_or_overlapping_output_never_touched(clean_case, monkeypatch, location):
    _forbid_fit(monkeypatch)
    if location == 'existing':
        clean_case['out'].mkdir(); (clean_case['out'] / 'sentinel').write_text('keep')
    else:
        parent = {'nested_legacy': clean_case['legacy'], 'nested_frozen': clean_case['frozen'],
                  'nested_history': clean_case['history'].parent}[location]
        clean_case['out'] = parent / 'new-C'
    with pytest.raises(ValueError, match='exists|overlap'):
        _run(clean_case)
    if location == 'existing':
        assert (clean_case['out'] / 'sentinel').read_text() == 'keep'
    else:
        assert not clean_case['out'].exists()


@pytest.mark.parametrize('bad_flag,bad_split', [(False, 'excluded'), (True, 'train')])
def test_history_is_evidence_only(clean_case, monkeypatch, bad_flag, bad_split):
    _forbid_fit(monkeypatch)
    pd.DataFrame([dict(episode_id='history:one', animal_id='1001',
        prediction_time='2024-01-01T12:00:00-06:00', outcome_time='2024-01-03T12:00:00-06:00',
        split=bad_split, reference_only_not_new_label=bad_flag)]).to_csv(clean_case['history'], index=False)
    clean_case['config'] = _config(clean_case)
    with pytest.raises(ValueError, match='reference-only'):
        _run(clean_case)


def test_historical_overlap_can_remove_all_reviewed_train_without_fit(clean_case, monkeypatch):
    _forbid_fit(monkeypatch)
    pd.DataFrame([dict(episode_id='history:one', animal_id='1001',
        prediction_time='2023-12-01T12:00:00-06:00', outcome_time='2024-02-01T12:00:00-06:00',
        split='excluded', reference_only_not_new_label=True)]).to_csv(clean_case['history'], index=False)
    clean_case['config'] = _config(clean_case)
    links, evidence = _identity(clean_case, [('A000001', '1001', 'matched')])
    result = _run(clean_case, identity_links=links, identity_evidence=evidence)
    assert result['status'] == 'no_safe_legacy_train'
    assert result['included_legacy_train'] == 0 and not clean_case['out'].exists()
    assert result['history_used_as_training_rows'] is False


def test_late_validation_failure_cannot_publish_partial_C(clean_case, monkeypatch):
    links, evidence = _identity(clean_case)
    def failure(root):
        raise RuntimeError('synthetic loader failure')
    monkeypatch.setattr(exporter, '_loader_check', failure)
    with pytest.raises(RuntimeError, match='synthetic loader failure'):
        _run(clean_case, identity_links=links, identity_evidence=evidence)
    assert not clean_case['out'].exists()
    assert not list(clean_case['out'].parent.glob('.austin-bundle-*'))


def test_same_toy_input_and_identity_produce_identical_complete_C_files(clean_case):
    links, evidence = _identity(clean_case)
    _run(clean_case, identity_links=links, identity_evidence=evidence)
    first = clean_case['out']
    clean_case['out'] = clean_case['tmp'] / 'second-C'
    _run(clean_case, identity_links=links, identity_evidence=evidence)
    second = clean_case['out']
    assert {p.name for p in first.iterdir()} == {p.name for p in second.iterdir()}
    for left in first.iterdir():
        assert left.read_bytes() == (second / left.name).read_bytes(), left.name
