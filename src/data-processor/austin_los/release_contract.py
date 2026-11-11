"""Promote the approved combined preview without fitting or cloud writes.

The ten data/preprocessor files retain their bytes. A new formal audit and a
separate provenance bundle record the real approval and verification evidence.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from los_cox_data.contract_merge import EOD, verify_sources
from los_cox_data.export_merged_competing import (
    LABEL_COLUMNS, SPLITS, load_frozen, sha256, verify_active_labels, write_json,
)
from los_cox_data.furcast_data import AAC_FEATURES, MIN_TIME_DAYS


CORE_FILES = {'intake_features.csv', 'labels_and_splits.csv', 'feature_names.json',
              'train_fitted_preprocessor.joblib', 'audit.json',
              *[f'{prefix}_{split}.{ext}' for split in SPLITS
                for prefix, ext in [('X', 'npz'), ('labels', 'csv')]]}
INDEX_COLUMNS = ['source_dataset', 'record_role', 'source_file', 'source_row',
                 'raw_record_id', 'raw_animal_id', 'raw_event_time', 'record_sha256']
TRACE_COLUMNS = ['episode_id', 'source_dataset', 'source_intake_file', 'source_intake_row',
                 'source_intake_rows', 'raw_animal_id', 'source_animal_key', 'raw_intake_datetime',
                 'source_outcome_file', 'source_outcome_rows', 'selected_outcome_rows_at_nearest_clock',
                 'ignored_outcome_equal_intake_clock', 'raw_outcome_type', 'observed_outcome_time',
                 'raw_intake_dict_conflict', 'raw_animal_type', 'raw_intake_type', 'raw_intake_condition',
                 'raw_sex_upon_intake', 'raw_breed', 'raw_color', 'raw_age_upon_intake', 'status',
                 'contract_censor_assumption', 'censor_crosses_next_intake']
ASSIGNMENT_COLUMNS = ['episode_id', 'source_dataset', 'raw_animal_id', 'source_animal_key',
                      'animal_id', 'prediction_time', 'outcome_time', 'observed_outcome_time',
                      'status', 'cohort_eligible', 'split', 'split_exclusion_reason',
                      'event_type', 'time', 'censor_cutoff', 'event_cause_snapshot',
                      'duration_days_snapshot', 'contract_censor_assumption', 'censor_crosses_next_intake']


def _metadata(path):
    path = Path(path)
    return {'size': path.stat().st_size, 'sha256': sha256(path)}


def _pinned(path, expected):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or _metadata(path) != {
            k: expected[k] for k in ('size', 'sha256')}:
        raise ValueError('Pinned regular input differs: ' + path.name)


def _read(path):
    return pd.read_csv(path, dtype={'episode_id': str, 'animal_id': str,
                                    'raw_animal_id': str}, float_precision='round_trip')


def _policy(config):
    policy = config['approved_policy']
    if (policy.get('confirmed') is not True or policy.get('feature_dimension') != 90 or
            policy.get('migration_policy') != 'retain_all_current' or
            policy.get('legacy_cutoff') != EOD or
            policy.get('identity_crosswalk_confirmed') is not False or
            not isinstance(policy.get('reference'), str) or not policy['reference'].strip() or
            not isinstance(policy.get('confirmation_source'), str) or not policy['confirmation_source'].strip()):
        raise ValueError('Explicit approved 90-column/EOD/retain-current policy is required')
    return copy.deepcopy(policy)


def _verify_preview(preview_dir, frozen_dir, config, frozen_ids_dir):
    if preview_dir.is_symlink() or not preview_dir.is_dir() or {x.name for x in preview_dir.iterdir()} != CORE_FILES:
        raise ValueError('Preview must contain exactly the 11 regular C files')
    if set(config['preview_files']) != CORE_FILES:
        raise ValueError('All 11 preview files must be pinned')
    for name, expected in config['preview_files'].items():
        _pinned(preview_dir / name, expected)
    features, master, frames = load_frozen(preview_dir)
    old_features, old_master, old_frames = load_frozen(frozen_dir)
    for split, short in [('validation', 'val'), ('test', 'test')]:
        if (preview_dir / f'labels_{split}.csv').read_bytes() != (frozen_dir / f'labels_{split}.csv').read_bytes():
            raise ValueError('Frozen evaluation label bytes changed: ' + split)
        ids_path = frozen_ids_dir / f'{short}_ids_v1.csv'
        _pinned(ids_path, config['frozen_split_ids'][short])
        produced = frames[split][['episode_id']].to_csv(index=False).encode()
        if produced != ids_path.read_bytes():
            raise ValueError('Frozen evaluation ID-list bytes/order differ: ' + split)
    current = master.loc[master.source_dataset.eq('austin_current')].set_index('episode_id')
    if set(current.index) != set(old_master.episode_id):
        raise ValueError('Retain-current policy requires original current episode universe')
    try:
        pd.testing.assert_frame_equal(current.loc[old_master.episode_id, old_master.columns.drop('episode_id')].reset_index(drop=True),
                                      old_master.drop(columns='episode_id').reset_index(drop=True), check_dtype=False,
                                      rtol=1e-10, atol=1e-12)
        pd.testing.assert_frame_equal(features.set_index('episode_id').loc[old_features.episode_id].reset_index(),
                                      old_features.reset_index(drop=True), check_dtype=False, rtol=1e-10, atol=1e-12)
        pd.testing.assert_frame_equal(frames['train'].iloc[:len(old_frames['train'])].reset_index(drop=True),
                                      old_frames['train'], check_dtype=False, rtol=1e-10, atol=1e-12)
    except AssertionError as error:
        raise ValueError('Original current features/splits/labels/order changed') from error
    active = pd.concat([frame.assign(split=split) for split, frame in frames.items()], ignore_index=True)
    verify_active_labels(active)
    legacy = master.loc[master.source_dataset.eq('austin_legacy') & master.split.isin(SPLITS)]
    if not legacy.split.eq('train').all() or not legacy.animal_id.eq(legacy.source_animal_key).all():
        raise ValueError('Legacy labels require source-qualified keys and train-only membership')
    if not legacy.source_animal_key.eq('legacy_' + legacy.raw_animal_id).all():
        raise ValueError('Legacy raw animal IDs were altered')
    pt = pd.to_datetime(legacy.prediction_time, utc=True, format='mixed', errors='coerce')
    ot = pd.to_datetime(legacy.outcome_time, utc=True, format='mixed', errors='coerce')
    C = pd.Timestamp(EOD).tz_convert('UTC')
    event = legacy.event_type.ne(0)
    if (pt.isna().any() or pt.gt(C).any() or
            not pd.to_datetime(legacy.censor_cutoff, utc=True, format='mixed').eq(C).all() or
            not (ot[event].notna() & ot[event].gt(pt[event]) & ot[event].le(C)).all() or
            ot[~event].notna().any()):
        raise ValueError('Legacy event clocks or source cutoff violate the approved contract')
    duration = (ot.where(event, C) - pt).dt.total_seconds() / 86400
    if not np.allclose(legacy.time, np.maximum(duration, MIN_TIME_DAYS), rtol=1e-10, atol=1e-12):
        raise ValueError('Legacy event/censor time does not match source cutoff')
    audit = json.loads((preview_dir / 'audit.json').read_text())
    if (audit.get('feature_columns') != 90 or audit.get('plan', {}).get('migration_policy') != 'retain_pending' or
            audit.get('plan', {}).get('removed_current_train_rows') != 0 or
            audit.get('legacy_observation', {}).get('cutoff_local') != EOD):
        raise ValueError('Pinned preview is not the approved retain/EOD/90 scenario')
    names = json.loads((preview_dir / 'feature_names.json').read_text())
    if (not isinstance(names, list) or len(names) != 90 or len(set(names)) != 90 or
            not all(isinstance(x, str) for x in names) or
            sha256(preview_dir / 'feature_names.json') != config['approved_feature_names_sha256']):
        raise ValueError('Approved ordered 90-column feature schema differs')
    processor = joblib.load(preview_dir / 'train_fitted_preprocessor.joblib')
    if processor.get_feature_names_out().tolist() != names:
        raise ValueError('Preprocessor output coordinates differ from feature names')
    indexed = features.set_index('episode_id')
    verified = {}
    for split, frame in frames.items():
        matrix = sparse.load_npz(preview_dir / f'X_{split}.npz').tocsr()
        if matrix.shape != (len(frame), 90) or not np.isfinite(matrix.data).all():
            raise ValueError('Nonfinite or misaligned matrix: ' + split)
        ordered = indexed.loc[frame.episode_id, AAC_FEATURES]
        for start in range(0, len(frame), 2048):
            end = min(start + 2048, len(frame))
            transformed = sparse.csr_matrix(processor.transform(ordered.iloc[start:end]))
            if (not np.isfinite(transformed.data).all() or
                    not np.allclose(transformed.toarray(), matrix[start:end].toarray(), rtol=1e-10, atol=1e-12)):
                raise ValueError('Matrix does not match its paired preprocessor/row order: ' + split)
        verified[split] = len(frame)
    if not legacy.censor_crosses_next_intake.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError('Legacy censor/re-intake flags must be explicit booleans')
    crossings = int(legacy.censor_crosses_next_intake.eq(True).sum())
    if crossings != audit['legacy_observation']['censor_assumption_crosses_later_intake_active_rows']:
        raise ValueError('Contract censor/re-intake assumption count differs from audit')
    return features, master, frames, audit, {'all_rows_transformed_without_fit': verified,
            'ordered_feature_names_preserved': True, 'current_features_labels_splits_order_preserved': True,
            'legacy_source_cutoff_verified': True, 'within_system_animal_disjoint': True,
            'cross_system_identity_proof_claimed': False, 'retained_censor_reintake_assumptions': crossings}


def promote_release(preview_dir, raw_dir, frozen_dir, review_dir, out_dir, provenance_dir, *, config,
                    frozen_ids_dir=None):
    """Verify and locally promote a pinned approved preview; never fit or publish."""
    preview_dir, raw_dir, frozen_dir, review_dir, out_dir, provenance_dir = map(
        Path, (preview_dir, raw_dir, frozen_dir, review_dir, out_dir, provenance_dir))
    policy = _policy(config)
    sources = (preview_dir, raw_dir, frozen_dir, review_dir, preview_dir.parent)
    if out_dir.exists() or out_dir.is_symlink() or provenance_dir.exists() or provenance_dir.is_symlink():
        raise ValueError('Formal core and provenance destinations must both be new')
    if (out_dir.parent.resolve() != provenance_dir.parent.resolve() or
            provenance_dir.name != out_dir.name + '_provenance'):
        raise ValueError('Provenance must be a separately named sibling of the core')
    for output in (out_dir, provenance_dir):
        for source in sources:
            if output.resolve().is_relative_to(source.resolve()) or source.resolve().is_relative_to(output.resolve()):
                raise ValueError('Formal outputs must not overlap source inputs')
    frozen_ids_dir = (Path(frozen_ids_dir) if frozen_ids_dir else
                      Path(__file__).resolve().parents[2] / 'model-training/austin_los/splits')
    before = verify_sources(raw_dir, frozen_dir, review_dir, config['source_config'])
    supplemental = {'source_record_index.csv': review_dir / 'source_record_index.csv',
                    'legacy_pairing_trace_local_only.csv': preview_dir.parent / 'legacy_pairing_trace_local_only.csv',
                    'legacy_pairing_summary.json': preview_dir.parent / 'legacy_pairing_summary.json'}
    if set(config['provenance_inputs']) != set(supplemental):
        raise ValueError('All provenance inputs must be pinned')
    for name, path in supplemental.items():
        _pinned(path, config['provenance_inputs'][name])
    features, master, frames, previous_audit, checks = _verify_preview(preview_dir, frozen_dir, config, frozen_ids_dir)
    index = _read(supplemental['source_record_index.csv'])
    trace = _read(supplemental['legacy_pairing_trace_local_only.csv'])
    if list(index.columns) != INDEX_COLUMNS or list(trace.columns) != TRACE_COLUMNS:
        raise ValueError('Provenance schema contains unexpected/protected fields')
    if trace.episode_id.duplicated().any() or set(trace.episode_id) != set(master.loc[master.source_dataset.eq('austin_legacy'), 'episode_id']):
        raise ValueError('Legacy trace episode universe differs from formal master')
    summary = json.loads(supplemental['legacy_pairing_summary.json'].read_text())
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='.combined-release-', dir=out_dir.parent))
    staged_core, staged_provenance = staging / 'core', staging / 'provenance'
    staged_core.mkdir(); staged_provenance.mkdir()
    try:
        for name in sorted(CORE_FILES - {'audit.json'}):
            shutil.copyfile(preview_dir / name, staged_core / name)
            _pinned(staged_core / name, config['preview_files'][name])
        audit = copy.deepcopy(previous_audit)
        audit.update({'preflight_only': False, 'release_ready': True,
                      'release_scope': 'approved local data release; cloud recovery/publication and training-loader verification recorded separately',
                      'decision_confirmation': policy, 'cutoff_clock_not_finally_confirmed': False,
                      'require_provenance_for_release': True,
                      'provenance_dvc_target': config['provenance_dvc_target'],
                      'release_checks': checks, 'model_training_executed': False,
                      'cloud_publication_performed_by_exporter': False, 'preprocessor_refit_executed': False,
                      'preprocessor_reused_from_pinned_approved_preview': True})
        audit['plan']['migration_policy'] = 'retain_all_current_approved'
        audit['plan']['retention_decision_confirmed'] = True
        audit['plan']['migration_records_confirmed'] = False
        write_json(staged_core / 'audit.json', audit)
        shutil.copyfile(supplemental['source_record_index.csv'], staged_provenance / 'source_record_index.csv')
        shutil.copyfile(supplemental['legacy_pairing_trace_local_only.csv'], staged_provenance / 'legacy_episode_sources.csv')
        master.reindex(columns=ASSIGNMENT_COLUMNS).to_csv(staged_provenance / 'episode_assignments.csv', index=False)
        write_json(staged_provenance / 'field_mappings.json', summary['field_mappings'])
        write_json(staged_provenance / 'input_manifest.json', {
            'sources': before, 'preview': config['preview_files'], 'provenance_inputs': config['provenance_inputs'],
            'frozen_split_ids': config['frozen_split_ids'], 'source_ms2_commit': config['source_config']['source_ms2_commit'],
            'spec_commit': config['source_config']['spec_commit']})
        write_json(staged_provenance / 'release_policy.json', policy)
        (staged_provenance / 'README.md').write_text(
            '# Combined Austin LOS v1 provenance\n\n'
            'The sibling core contains exactly 11 training-data files. This separately DVC-managed directory retains '
            'record hashes, episode lineage, mapping/exclusion and explicit release policy. No names, locations or credentials are included.\n\n'
            'The 90-column preprocessor was reused from the pinned approved preview, without refit. It requires a future '
            'newly trained model. Cross-system physical-animal identity remains unidentified; source prefixes only '
            'support within-system grouping. Administrative censoring at May5 EOD is the accepted contract assumption, '
            'including the separately counted episodes spanning a later intake.\n\n'
            'Reproduce locally (no training or cloud writes):\n\n'
            '```sh\npython -m los_cox_data.release_contract --preview-dir PREVIEW --raw-dir RAW --frozen-dir FROZEN '
            '--review-dir REVIEW --out NEW_CORE --provenance-out NEW_CORE_provenance --config configs/combined_release_v1.json\n```\n\n'
            'Cloud push, empty-cache recovery, publisher receipt and training-loader checks are separate evidence; '
            'this promotion does not claim their completion.\n')
        core_manifest = {x.name: _metadata(x) for x in sorted(staged_core.iterdir())}
        prov_manifest = {x.name: _metadata(x) for x in sorted(staged_provenance.iterdir())}
        write_json(staged_provenance / 'artifact_manifest.json', {'core_files': core_manifest,
            'provenance_files_excluding_this_manifest': prov_manifest,
            'self_hash_excluded': True, 'core_does_not_embed_provenance_digest': True})
        if {x.name for x in staged_core.iterdir()} != CORE_FILES:
            raise ValueError('Formal core file inventory differs')
        if before != verify_sources(raw_dir, frozen_dir, review_dir, config['source_config']):
            raise ValueError('Source inputs changed during promotion')
        for name in CORE_FILES:
            _pinned(preview_dir / name, config['preview_files'][name])
        for name, path in supplemental.items():
            _pinned(path, config['provenance_inputs'][name])
        if out_dir.exists() or out_dir.is_symlink() or provenance_dir.exists() or provenance_dir.is_symlink():
            raise ValueError('Destination appeared during promotion; refusing replacement')
        # Both complete siblings are staged before either rename. Roll back our
        # own first rename if the second fails; never remove a foreign target.
        os.rename(staged_provenance, provenance_dir)
        try:
            os.rename(staged_core, out_dir)
        except BaseException:
            os.rename(provenance_dir, staged_provenance)
            raise
        return {'status': 'local_formal_release_prepared', 'core_files': core_manifest,
                'core_file_count': 11, 'provenance_file_count': len(list(provenance_dir.iterdir())),
                'checks': checks, 'decision_confirmation': policy, 'preprocessor_refit_executed': False,
                'split_event_counts': {s: {str(k): int(v) for k, v in f.event_type.value_counts().items()}
                                       for s, f in frames.items()},
                'model_training_executed': False, 'cloud_publication_executed': False,
                'DVC_push_or_empty_cache_recovery_claimed': False}
    finally:
        shutil.rmtree(staging)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('preview-dir', 'raw-dir', 'frozen-dir', 'review-dir', 'out', 'provenance-out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--config', type=Path, default=Path(__file__).parent / 'configs/combined_release_v1.json')
    args = parser.parse_args()
    result = promote_release(args.preview_dir, args.raw_dir, args.frozen_dir, args.review_dir,
                             args.out, args.provenance_out, config=json.loads(args.config.read_text()))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
