"""Synthetic 90-coordinate sklearn promotion tests; no production export."""
from copy import deepcopy
import hashlib
import json

import joblib
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder

from los_cox_data.tests.test_contract_plan import current_bundle, plan
from los_cox_data.contract_merge import EOD
from los_cox_data.export_merged_competing import deterministic_sparse_npz
from los_cox_data.furcast_data import AAC_FEATURES, CURRENT_CUTOFFS
from los_cox_data.release_contract import CORE_FILES, INDEX_COLUMNS, TRACE_COLUMNS, promote_release


def meta(path):
    return {'size': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def bundle(root, features, master, split_frames, processor, audit):
    root.mkdir()
    features.to_csv(root / 'intake_features.csv', index=False)
    master.to_csv(root / 'labels_and_splits.csv', index=False)
    for split, frame in split_frames.items():
        frame.to_csv(root / f'labels_{split}.csv', index=False)
        values = processor.transform(features.set_index('episode_id').loc[frame.episode_id, AAC_FEATURES])
        deterministic_sparse_npz(root / f'X_{split}.npz', values)
    joblib.dump(processor, root / 'train_fitted_preprocessor.joblib', compress=0)
    dump(root / 'feature_names.json', processor.get_feature_names_out().tolist())
    dump(root / 'audit.json', audit)


@pytest.fixture
def release(tmp_path):
    inputs = tmp_path / 'inputs'
    inputs.mkdir()
    raw, frozen, review, ids = [inputs / x for x in ['raw', 'frozen', 'review', 'ids']]
    for path in [raw, review, ids]:
        path.mkdir()
    (raw / 'snapshot.json').write_text('{"synthetic_fixture":true}\n')
    features, master, frames, audit_plan = plan()
    legacy_mask = master.source_dataset.eq('austin_legacy')
    master.loc[legacy_mask, 'censor_cutoff'] = EOD
    frames['train'].loc[frames['train'].animal_id.str.startswith('legacy_'), 'censor_cutoff'] = EOD
    cf, cm, baseline = current_bundle()
    # Real sklearn transform with 90 coordinates; explicit unused categories are
    # synthetic fixture content, not any real-data category assumptions.
    processor = ColumnTransformer([
        ('species', OneHotEncoder(categories=[['Cat', 'Dog', *[f'SYNTHETIC_{i}' for i in range(86)]]],
                                  handle_unknown='ignore'), ['species']),
        ('numbers', 'passthrough', ['age_days_approx', 'intake_month']),
    ])
    processor.fit(cf.loc[cf.episode_id.isin(baseline['train'].episode_id), AAC_FEATURES])
    bundle(frozen, cf, cm, baseline, processor, {})
    for split, short in [('validation', 'val'), ('test', 'test')]:
        baseline[split][['episode_id']].to_csv(ids / f'{short}_ids_v1.csv', index=False)
    processor.fit(features.loc[features.episode_id.isin(frames['train'].episode_id), AAC_FEATURES])
    preview = inputs / 'preflight' / 'retain_eod'
    preview.parent.mkdir()
    bundle(preview, features, master, frames, processor, {
        'feature_columns': 90, 'preflight_only': True, 'release_ready': False,
        'cutoff_clock_not_finally_confirmed': True, 'plan': audit_plan,
        'decision_confirmation': {'confirmed': False, 'reference': ''},
        'legacy_observation': {'cutoff_local': EOD, 'censor_assumption_crosses_later_intake_active_rows': 0}})
    index = pd.DataFrame([{column: 'synthetic' for column in INDEX_COLUMNS}])
    index.to_csv(review / 'source_record_index.csv', index=False)
    legacy_ids = master.loc[master.source_dataset.eq('austin_legacy'), 'episode_id'].tolist()
    trace = pd.DataFrame([{column: '' for column in TRACE_COLUMNS} for _ in legacy_ids])
    trace['episode_id'] = legacy_ids
    trace['source_dataset'] = 'austin_legacy'
    trace.to_csv(preview.parent / 'legacy_pairing_trace_local_only.csv', index=False)
    dump(preview.parent / 'legacy_pairing_summary.json', {'field_mappings': {'synthetic': 'fixture only'}})
    config = {
        'approved_policy': {'confirmed': True, 'reference': 'SYNTHETIC TEST APPROVAL ONLY',
                            'confirmation_source': 'SYNTHETIC TEST APPROVAL ONLY', 'feature_dimension': 90,
                            'legacy_cutoff': EOD, 'migration_policy': 'retain_all_current', 'identity_crosswalk_confirmed': False},
        'approved_feature_names_sha256': meta(preview / 'feature_names.json')['sha256'],
        'preview_files': {p.name: meta(p) for p in preview.iterdir()},
        'source_config': {'source_ms2_commit': '5' * 40, 'spec_commit': 'f' * 40,
                          'inputs': {'raw': {'snapshot.json': meta(raw / 'snapshot.json')},
                                     'frozen': {p.name: meta(p) for p in frozen.iterdir()},
                                     'review': {'source_record_index.csv': meta(review / 'source_record_index.csv')}}},
        'frozen_split_ids': {short: meta(ids / f'{short}_ids_v1.csv') for short in ['val', 'test']},
        'provenance_inputs': {'source_record_index.csv': meta(review / 'source_record_index.csv'),
            'legacy_pairing_trace_local_only.csv': meta(preview.parent / 'legacy_pairing_trace_local_only.csv'),
            'legacy_pairing_summary.json': meta(preview.parent / 'legacy_pairing_summary.json')},
        'provenance_dvc_target': 'results/austin_los/combined_competing/v1_provenance.dvc'}
    out = tmp_path / 'release' / 'v1'
    return dict(preview=preview, raw=raw, frozen=frozen, review=review, ids=ids,
                out=out, provenance=out.with_name('v1_provenance'), config=config)


def promote(r):
    return promote_release(r['preview'], r['raw'], r['frozen'], r['review'], r['out'], r['provenance'],
                           config=r['config'], frozen_ids_dir=r['ids'])


def repin(r, name):
    r['config']['preview_files'][name] = meta(r['preview'] / name)


def test_exact11_ten_files_identical_safe_provenance_all_rows_transformed_no_refit(release, monkeypatch):
    r = release
    before = {p.name: p.read_bytes() for p in r['preview'].iterdir()}
    transformed = []
    original = ColumnTransformer.transform
    def tracked(self, values, *args, **kwargs):
        transformed.append(len(values))
        return original(self, values, *args, **kwargs)
    def forbidden(*args, **kwargs):
        raise AssertionError('Promotion cannot fit a preprocessor')
    monkeypatch.setattr(ColumnTransformer, 'fit', forbidden)
    monkeypatch.setattr(ColumnTransformer, 'transform', tracked)
    result = promote(r)
    assert sum(transformed) == 7
    assert {p.name for p in r['out'].iterdir()} == CORE_FILES
    for name in CORE_FILES - {'audit.json'}:
        assert (r['out'] / name).read_bytes() == before[name]
    audit = json.loads((r['out'] / 'audit.json').read_text())
    assert audit['release_ready'] is True and audit['preflight_only'] is False
    assert audit['cutoff_clock_not_finally_confirmed'] is False
    assert audit['decision_confirmation']['feature_dimension'] == 90
    assert audit['decision_confirmation']['identity_crosswalk_confirmed'] is False
    assert audit['require_provenance_for_release'] is True
    assert audit['provenance_dvc_target'] == r['config']['provenance_dvc_target']
    assert audit['plan']['migration_records_confirmed'] is False
    assert audit['plan']['retention_decision_confirmed'] is True
    assert audit['cloud_publication_performed_by_exporter'] is False
    assert result['cloud_publication_executed'] is False
    assert result['preprocessor_refit_executed'] is False
    assert result['checks']['all_rows_transformed_without_fit'] == {'train': 4, 'validation': 2, 'test': 1}
    assert len(list(r['provenance'].iterdir())) == 8
    for name in ['source_record_index.csv', 'legacy_episode_sources.csv', 'episode_assignments.csv']:
        assert not {'name', 'location', 'found_location', 'credentials'} & set(pd.read_csv(r['provenance'] / name).columns)
    manifest = json.loads((r['provenance'] / 'artifact_manifest.json').read_text())
    assert set(manifest['core_files']) == CORE_FILES
    assert manifest['self_hash_excluded'] is True
    assert 'artifact_manifest.json' not in manifest['provenance_files_excluding_this_manifest']
    assert {p.name: p.read_bytes() for p in r['preview'].iterdir()} == before
    assert not list(r['out'].parent.glob('.combined-release-*'))


@pytest.mark.parametrize('field,value', [('confirmed', False), ('feature_dimension', 86),
    ('legacy_cutoff', '2025-05-05T00:00:00-05:00'), ('migration_policy', 'exclude_current_train_may5'),
    ('identity_crosswalk_confirmed', True), ('reference', '')])
def test_policy_must_match_approved_scope(release, field, value):
    release['config']['approved_policy'][field] = value
    with pytest.raises(ValueError):
        promote(release)
    assert not release['out'].exists()


@pytest.mark.parametrize('bad', ['existing_core', 'existing_provenance', 'dangling_core', 'overlap'])
def test_no_overwrite_or_source_overlap(release, bad):
    r = release
    r['out'].parent.mkdir()
    if bad == 'existing_core': r['out'].mkdir()
    elif bad == 'existing_provenance': r['provenance'].mkdir()
    elif bad == 'dangling_core': r['out'].symlink_to('missing')
    else:
        r['out'] = r['preview'] / 'v1'
        r['provenance'] = r['out'].with_name('v1_provenance')
    with pytest.raises(ValueError): promote(r)


@pytest.mark.parametrize('bad', ['source_hash', 'preview_hash', 'extra_core', 'split_ids', 'trace_protected'])
def test_hash_inventory_frozen_ids_and_safe_trace_required(release, bad):
    r = release
    if bad == 'source_hash': (r['raw'] / 'snapshot.json').write_text('{}')
    elif bad == 'preview_hash': (r['preview'] / 'audit.json').write_text('{}')
    elif bad == 'extra_core': (r['preview'] / 'manifest.json').write_text('{}')
    elif bad == 'split_ids': (r['ids'] / 'val_ids_v1.csv').write_text('episode_id\nwrong\n')
    else:
        p = r['preview'].parent / 'legacy_pairing_trace_local_only.csv'
        frame = pd.read_csv(p); frame['name'] = 'MUST NOT RELEASE'; frame.to_csv(p, index=False)
        r['config']['provenance_inputs'][p.name] = meta(p)
    with pytest.raises(ValueError): promote(r)
    assert not r['out'].exists() and not r['provenance'].exists()


@pytest.mark.parametrize('bad', ['matrix_value', 'matrix_row_order', 'name_order', 'legacy_cutoff', 'raw_id'])
def test_repinned_semantic_corruption_rejected(release, bad):
    r = release
    if bad in ['matrix_value', 'matrix_row_order']:
        p = r['preview'] / 'X_train.npz'
        values = sparse.load_npz(p).toarray()
        if bad == 'matrix_value': values[0, 0] = 123.
        else: values = values[::-1]
        sparse.save_npz(p, sparse.csr_matrix(values)); repin(r, p.name)
    elif bad == 'name_order':
        p = r['preview'] / 'feature_names.json'
        names = json.loads(p.read_text()); names[0], names[1] = names[1], names[0]; dump(p, names)
        repin(r, p.name); r['config']['approved_feature_names_sha256'] = meta(p)['sha256']
    else:
        p = r['preview'] / 'labels_and_splits.csv'
        master = pd.read_csv(p, dtype={'animal_id': str, 'raw_animal_id': str})
        selected = master.source_dataset.eq('austin_legacy')
        if bad == 'legacy_cutoff':
            master.loc[selected, 'censor_cutoff'] = CURRENT_CUTOFFS['train']
            q = r['preview'] / 'labels_train.csv'
            frame = pd.read_csv(q, dtype={'animal_id': str})
            frame.loc[frame.animal_id.str.startswith('legacy_'), 'censor_cutoff'] = CURRENT_CUTOFFS['train']
            frame.to_csv(q, index=False); repin(r, q.name)
        else: master.loc[selected, 'raw_animal_id'] = 'GUESSED'
        master.to_csv(p, index=False); repin(r, p.name)
    with pytest.raises((ValueError, AssertionError)): promote(r)
    assert not r['out'].exists() and not r['provenance'].exists()


def test_copy_failure_cleans_both_staging_and_destinations(release, monkeypatch):
    from los_cox_data import release_contract
    def failure(*args, **kwargs): raise OSError('synthetic copy failure')
    monkeypatch.setattr(release_contract.shutil, 'copyfile', failure)
    with pytest.raises(OSError, match='synthetic'): promote(release)
    assert not release['out'].exists() and not release['provenance'].exists()
    assert not list(release['out'].parent.glob('.combined-release-*'))


def test_source_change_during_transform_prevents_commit_and_cleans_stage(release, monkeypatch):
    original = ColumnTransformer.transform
    def changed(self, values, *args, **kwargs):
        (release['raw'] / 'snapshot.json').write_text('{"changed_during_validation":true}')
        return original(self, values, *args, **kwargs)
    monkeypatch.setattr(ColumnTransformer, 'transform', changed)
    with pytest.raises(ValueError, match='Pinned input changed'):
        promote(release)
    assert not release['out'].exists() and not release['provenance'].exists()
    assert not list(release['out'].parent.glob('.combined-release-*'))


def test_second_rename_failure_rolls_back_our_first_completed_sibling(release, monkeypatch):
    from los_cox_data import release_contract
    original = release_contract.os.rename
    def fail_core(source, target):
        if source.name == 'core':
            raise OSError('synthetic second rename failure')
        return original(source, target)
    monkeypatch.setattr(release_contract.os, 'rename', fail_core)
    with pytest.raises(OSError, match='second rename'):
        promote(release)
    assert not release['out'].exists() and not release['provenance'].exists()
    assert not list(release['out'].parent.glob('.combined-release-*'))
