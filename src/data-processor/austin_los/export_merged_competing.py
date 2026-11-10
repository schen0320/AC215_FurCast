"""Frozen-evaluation Austin preprocessing; legacy identity review fails closed.

This fits a feature transformer, never a prediction model. The default output is
a review candidate when the legacy/current identity crosswalk is unavailable.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import shutil
import time
import zipfile

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
import scipy
import sklearn

from los_cox_data.furcast_data import (AAC_FEATURES, CURRENT_CUTOFFS, NEW_ADOPTIONS,
                                    NEW_OTHER_EXITS, feature_guard, local_times)
from los_cox_data.train_only_preprocessing import fit_competing_preprocessor

MS2_COMMIT = '5b957962138e17f7b745d518da944a98d2f11055'
LABEL_COLUMNS = ['episode_id', 'animal_id', 'prediction_time', 'censor_cutoff',
                 'event_type', 'time', 'event_cause_snapshot', 'duration_days_snapshot', 'matrix_row']
RAW_FILES = {'legacy_intakes': 'wter-evkm.json', 'legacy_outcomes': '9t4d-g238.json',
             'current_intakes': 'pyqf-r2dc.json', 'current_outcomes': 'gsvs-ypi7.json'}
SPLITS = ('train', 'validation', 'test')


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False,
                                   allow_nan=False) + '\n')


def read_labels(path):
    return pd.read_csv(path, dtype={'episode_id': str, 'animal_id': str})


def load_frozen(frozen_dir):
    """Read labels as opaque identifiers; retain each original matrix row order."""
    frozen_dir = Path(frozen_dir)
    features = pd.read_csv(frozen_dir / 'intake_features.csv', dtype={'episode_id': str})
    feature_guard(features.columns.drop('episode_id'), 'austin')
    labels = read_labels(frozen_dir / 'labels_and_splits.csv')
    frames = {s: read_labels(frozen_dir / f'labels_{s}.csv') for s in SPLITS}
    if labels.episode_id.duplicated().any() or features.episode_id.duplicated().any():
        raise ValueError('Frozen episode identifiers are not unique')
    if set(features.episode_id) != set(labels.episode_id):
        raise ValueError('Frozen feature/label membership differs')
    for split, frame in frames.items():
        if list(frame.columns) != LABEL_COLUMNS:
            raise ValueError('Unexpected frozen label schema')
        if not np.array_equal(frame.matrix_row.to_numpy(), np.arange(len(frame))):
            raise ValueError('Frozen matrix_row is not physical row order')
        master = labels.set_index('episode_id', drop=False).loc[frame.episode_id]
        if not master.split.eq(split).all():
            raise ValueError('Frozen master split membership differs')
        for col in LABEL_COLUMNS:
            if col == 'matrix_row':
                continue
            pd.testing.assert_series_equal(master[col].reset_index(drop=True),
                                           frame[col].reset_index(drop=True), check_names=False,
                                           check_dtype=False)
    verify_active_labels(pd.concat([f.assign(split=s) for s, f in frames.items()], ignore_index=True))
    return features, labels, frames


def verify_active_labels(labels):
    active = labels.loc[labels.split.isin(SPLITS)]
    if active.episode_id.isna().any() or active.episode_id.duplicated().any():
        raise ValueError('Missing or duplicate active episode')
    if (active.groupby('animal_id', dropna=False).split.nunique() > 1).any():
        raise ValueError('Canonical animal identity crosses an active split')
    if not active.event_type.isin([0, 1, 2]).all():
        raise ValueError('Invalid competing event code')
    numeric = pd.to_numeric(active.time, errors='coerce')
    if not np.isfinite(numeric).all() or not numeric.gt(0).all():
        raise ValueError('Invalid observed/censored time')


def deterministic_sparse_npz(path, values):
    """SciPy-compatible CSR NPZ with fixed ZIP headers, unlike save_npz timestamps."""
    matrix = sparse.csr_matrix(values)
    matrix.sort_indices()
    if not np.isfinite(matrix.data).all():
        raise ValueError('Nonfinite matrix values')
    arrays = {'indices': matrix.indices, 'indptr': matrix.indptr,
              'format': np.asarray(b'csr'), 'shape': np.asarray(matrix.shape), 'data': matrix.data}
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for key in sorted(arrays):
            payload = io.BytesIO()
            np.save(payload, arrays[key], allow_pickle=False)
            member = zipfile.ZipInfo(key + '.npy', date_time=(1980, 1, 1, 0, 0, 0))
            member.compress_type = zipfile.ZIP_DEFLATED
            member.external_attr = 0o600 << 16
            archive.writestr(member, payload.getvalue(), compress_type=zipfile.ZIP_DEFLATED,
                             compresslevel=6)
    return matrix


def verify_frozen_eval(frozen_dir, out_dir):
    """Preserve both CSV bytes and membership/labels/matrix row ordering."""
    for split in ('validation', 'test'):
        source = Path(frozen_dir) / f'labels_{split}.csv'
        target = Path(out_dir) / source.name
        if source.read_bytes() != target.read_bytes():
            raise ValueError(f'Frozen {split} labels changed')
        frame = read_labels(target)
        matrix = sparse.load_npz(Path(out_dir) / f'X_{split}.npz')
        if matrix.shape[0] != len(frame) or not np.array_equal(frame.matrix_row, np.arange(len(frame))):
            raise ValueError(f'{split} matrix/label row mismatch')
    return {'validation_labels_byte_identical': True, 'test_labels_byte_identical': True,
            'matrix_row_contract_preserved': True}


def verify_inputs(raw_dir, frozen_dir, config):
    expected = config['input_files']
    actual = {}
    for role, root in [('raw', Path(raw_dir)), ('frozen', Path(frozen_dir))]:
        files = expected[role]
        present = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
        if present != set(files) or any(p.is_symlink() for p in root.rglob('*')):
            raise ValueError(f'{role} directory differs from the frozen file inventory')
        actual[role] = {}
        for name, meta in sorted(files.items()):
            path = root / name
            value = {'size': path.stat().st_size, 'sha256': sha256(path)}
            if value != {'size': meta['size'], 'sha256': meta['sha256']}:
                raise ValueError(f'Input differs from MS2: {role}/{name}')
            actual[role][name] = value
    return actual


def source_index(raw_tables, out):
    """Record source positions and digests, excluding names, addresses and locations."""
    import csv
    fields = ['source_dataset', 'record_role', 'source_file', 'source_row', 'raw_record_id',
              'raw_animal_id', 'raw_event_time', 'record_sha256']
    with Path(out).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        for role, rows in raw_tables.items():
            era, kind = role.split('_')
            clock = 'datetime' if era == 'legacy' else ('source_date' if kind == 'intakes' else 'outcome_date')
            for pos, row in enumerate(rows):
                payload = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
                writer.writerow(dict(source_dataset='austin_' + era, record_role=kind,
                                     source_file=RAW_FILES[role], source_row=pos,
                                     raw_record_id=row.get('id', ''), raw_animal_id=row.get('animal_id', ''),
                                     raw_event_time=row.get(clock, ''),
                                     record_sha256=hashlib.sha256(payload).hexdigest()))


def identity_reference(current_labels, current_outcomes):
    """Include outcome-linked historical stays in the identity/timeline guard.

    These auxiliary rows are evidence for quarantine only, never new training
    episodes or new evaluation labels. Multiple outcomes are retained verbatim
    as separate references; no first-outcome selection or cross-era pairing.
    """
    start, _ = local_times(current_outcomes.intake_date)
    end, _ = local_times(current_outcomes.outcome_date)
    master_start = pd.to_datetime(current_labels.prediction_time, utc=True)
    keys = set(zip(current_labels.animal_id.astype(str), master_start))
    records = []
    for pos, row in enumerate(current_outcomes.itertuples(index=False)):
        animal = str(row.animal_id)
        st, en = start.iloc[pos], end.iloc[pos]
        key = (animal, st.tz_convert('UTC') if pd.notna(st) else pd.NaT)
        if key in keys:
            continue
        cause = ('adoption' if row.outcome_status in NEW_ADOPTIONS else
                 'other_exit' if row.outcome_status in NEW_OTHER_EXITS else 'unresolved')
        records.append({'episode_id': f'austin_current_outcome_reference:{pos}', 'animal_id': animal,
                        'prediction_time': st, 'outcome_time': en, 'split': 'excluded',
                        'event_cause_snapshot': cause, 'source_dataset': 'austin_current',
                        'source_outcome_row': pos, 'reference_only_not_new_label': True})
    history = pd.DataFrame(records, columns=['episode_id', 'animal_id', 'prediction_time', 'outcome_time',
                                            'split', 'event_cause_snapshot', 'source_dataset',
                                            'source_outcome_row', 'reference_only_not_new_label'])
    reference = pd.concat([current_labels, history], ignore_index=True, sort=False)
    return reference, history


def export_review(raw_dir, frozen_dir, out, config, crosswalk=None, log=None):
    """Export candidates without asserting identity independence for unmapped legacy."""
    from los_cox_data.audit_merged_inputs import audit_inputs
    from los_cox_data.merged_episodes import (harmonize_features, legacy_candidates,
                                            apply_identity_review)
    raw_dir, frozen_dir, out = map(Path, (raw_dir, frozen_dir, out))
    if log:
        log = Path(log)
        if any(log.resolve().is_relative_to(root.resolve()) for root in (raw_dir, frozen_dir, out)):
            raise ValueError('Timing logs must be outside both frozen inputs and versioned output')
        if log.exists():
            raise ValueError('Timing log already exists; preserve prior run logs and choose a new path')
    if config['source_commit'] != MS2_COMMIT or config['cutoffs'] != CURRENT_CUTOFFS:
        raise ValueError('This version requires the exact frozen MS2 baseline/cutoffs')
    if out.exists() and any(out.iterdir()):
        raise ValueError('Output must be new or empty; existing snapshots are never overwritten')
    for root in (raw_dir.resolve(), frozen_dir.resolve()):
        if out.resolve().is_relative_to(root) or root.is_relative_to(out.resolve()):
            raise ValueError('Input/output directories must not overlap')
    out.mkdir(parents=True, exist_ok=True)
    stages = []
    def stage(name, action):
        start = time.perf_counter()
        try:
            value = action()
        except Exception:
            stages.append({'stage': name, 'status': 'failed', 'elapsed_seconds': time.perf_counter() - start})
            if log:
                write_json(log, {'stages': stages, 'model_training_executed': False})
            raise
        stages.append({'stage': name, 'status': 'passed', 'elapsed_seconds': time.perf_counter() - start})
        if log:
            write_json(log, {'stages': stages, 'model_training_executed': False})
        return value
    inputs = stage('verify_frozen_inputs', lambda: verify_inputs(raw_dir, frozen_dir, config))
    raw_audit = stage('audit_raw_before_cleaning', lambda: audit_inputs(raw_dir, MS2_COMMIT))
    write_json(out / 'raw_data_audit.json', raw_audit)
    features, current, frozen = stage('read_frozen_evaluation', lambda: load_frozen(frozen_dir))
    raw = {role: json.loads((raw_dir / name).read_bytes()) for role, name in RAW_FILES.items()}
    tables = {role: pd.DataFrame(rows) for role, rows in raw.items()}
    legacy, legacy_features, provenance, legacy_report = stage('rebuild_legacy_competing_candidates',
        lambda: legacy_candidates(tables['legacy_intakes'], tables['legacy_outcomes'], CURRENT_CUTOFFS['train']))
    identity_current, history = identity_reference(current, tables['current_outcomes'])
    legacy, identity_report = stage('apply_cross_source_identity_gate',
        lambda: apply_identity_review(legacy, identity_current, crosswalk))
    identity_report['current_outcome_only_history_references'] = len(history)
    current = current.copy()
    current['raw_animal_id'] = current.animal_id.astype(str)
    current['canonical_animal_id'] = current.animal_id.astype(str)
    current['source_dataset'] = 'austin_current'
    # Frozen train censoring is supported by a known paired event after C.
    uncertain_train = current.split.eq('train') & ~current.status.eq('paired')
    current.loc[uncertain_train, 'split'] = 'quarantined'
    current.loc[uncertain_train, 'split_exclusion_reason'] = 'training_unresolved_outcome_unverified'
    legacy['raw_animal_id'] = legacy.animal_id.astype(str)
    legacy['animal_id'] = legacy.canonical_animal_id.fillna(legacy.raw_animal_id).astype(str)
    cf, current_mapping = harmonize_features(features, 'current')
    # legacy_candidates already harmonizes its returned feature table once.
    lf, legacy_mapping = legacy_features, legacy_report['feature_mapping_audit']
    combined_features = pd.concat([cf, lf], ignore_index=True)
    combined = pd.concat([current, legacy], ignore_index=True, sort=False)
    if combined.episode_id.duplicated().any() or combined_features.episode_id.duplicated().any():
        raise ValueError('Cross-source episode identifier collision')
    verify_active_labels(combined)
    training = frozen['train'].loc[~frozen['train'].episode_id.isin(current.loc[uncertain_train, 'episode_id'])].copy()
    extra = legacy.loc[legacy.split.eq('train')].sort_values('episode_id').copy()
    training = pd.concat([training, extra.reindex(columns=LABEL_COLUMNS)], ignore_index=True)
    training['matrix_row'] = np.arange(len(training))
    split_frames = {'train': training, 'validation': frozen['validation'], 'test': frozen['test']}
    active = pd.concat([frame.assign(split=name) for name, frame in split_frames.items()], ignore_index=True)
    verify_active_labels(active)
    ordered_ids = active.episode_id.tolist()
    ordered_features = combined_features.set_index('episode_id').loc[ordered_ids].reset_index()
    feature_guard(ordered_features.columns.drop('episode_id'), 'austin')
    processor, matrices = stage('fit_train_only_preprocessor',
        lambda: fit_competing_preprocessor(ordered_features, active[['episode_id', 'animal_id', 'split']]))
    shapes = {}
    for split, frame in split_frames.items():
        matrix = deterministic_sparse_npz(out / f'X_{split}.npz', matrices[split])
        if matrix.shape[0] != len(frame):
            raise ValueError('Matrix row count differs from label row count')
        shapes[split] = list(matrix.shape)
        if split in ('validation', 'test'):
            shutil.copyfile(frozen_dir / f'labels_{split}.csv', out / f'labels_{split}.csv')
        else:
            frame[LABEL_COLUMNS].to_csv(out / 'labels_train.csv', index=False, lineterminator='\n')
    joblib.dump(processor, out / 'train_fitted_preprocessor.joblib', compress=0)
    names = processor.get_feature_names_out().tolist()
    write_json(out / 'feature_names.json', names)
    combined_features.to_csv(out / 'intake_features.csv', index=False, lineterminator='\n')
    combined.to_csv(out / 'labels_and_splits.csv', index=False, lineterminator='\n')
    legacy.to_csv(out / 'legacy_candidates.csv', index=False, lineterminator='\n')
    provenance.to_csv(out / 'legacy_episode_provenance.csv', index=False, lineterminator='\n')
    history.to_csv(out / 'current_history_links.csv', index=False, lineterminator='\n')
    if crosswalk is not None:
        crosswalk[['legacy_animal_id', 'current_animal_id', 'status']].sort_values('legacy_animal_id').to_csv(
            out / 'reviewed_identity_crosswalk.csv', index=False, lineterminator='\n')
    combined.loc[~combined.split.isin(SPLITS)].to_csv(out / 'exclusions.csv', index=False, lineterminator='\n')
    source_index(raw, out / 'source_record_index.csv')
    mapping = {'current': current_mapping, 'legacy': legacy_mapping}
    write_json(out / 'schema_mappings.json', mapping)
    write_json(out / 'input_manifest.json', {'source_commit': MS2_COMMIT, 'files': inputs,
                                           'dvc_targets': config['dvc_targets']})
    evaluation = stage('verify_frozen_evaluation_and_input_immutability',
                       lambda: verify_frozen_eval(frozen_dir, out))
    if inputs != verify_inputs(raw_dir, frozen_dir, config):
        raise ValueError('Frozen input files changed during preprocessing')
    ready = crosswalk is not None and len(extra) > 0
    blockers = [] if ready else ['Authoritative legacy/current animal-ID crosswalk is absent or admits no safe legacy training rows.']
    versions = {'python': platform.python_version(), 'numpy': np.__version__, 'pandas': pd.__version__,
                'scipy': scipy.__version__, 'scikit_learn': sklearn.__version__, 'joblib': joblib.__version__}
    audit = {'schema_version': 1, 'dataset_version': 'austin_merged_competing_v1_review',
             'execution_status': 'passed', 'training_ready': ready,
             'delivery_status': 'release_candidate' if ready else 'blocked_legacy_identity', 'blockers': blockers,
             'source_commit': MS2_COMMIT, 'cutoffs_current_frozen': CURRENT_CUTOFFS,
             'model_training_executed': False, 'model_deployment_executed': False,
             'legacy': legacy_report, 'identity': identity_report,
             'frozen_eval': evaluation, 'matrix_shapes': shapes,
             'split_counts': {s: len(frame) for s, frame in split_frames.items()},
             'included_legacy_train': len(extra), 'current_train_unverified_removed': int(uncertain_train.sum()),
             'fit_scope': 'train only; validation/test transform only', 'fit_episode_count': len(training),
             'fit_episode_membership_sha256': hashlib.sha256('\n'.join(training.episode_id).encode()).hexdigest(),
             'feature_inputs': AAC_FEATURES, 'feature_columns': len(names),
             'time_floor_days': 0.5, 'new_preprocessor_requires_new_model': True,
             'unresolved_legacy_administrative_censors_created': 0,
             'new_p99_cleaning_threshold_fitted': False,
             'frozen_eval_inherited_assumptions': {
                 'unmatched_current_censor_labels_preserved': True,
                 'MS2_global_snapshot_p99_not_reestimated': True,
                 'historical_minimum_time_floor_exceptions_preserved': True,
                 'note': 'Inherited labels remain a baseline contract, not newly verified follow-up status.'},
             'versions': versions}
    write_json(out / 'audit.json', audit)
    write_json(out / 'artifact_manifest.json', {
        'schema_version': 1, 'files': {f.name: {'size': f.stat().st_size, 'sha256': sha256(f)}
                                     for f in sorted(out.iterdir()) if f.is_file()}})
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', required=True, type=Path)
    parser.add_argument('--frozen-dir', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--config', type=Path, default=Path(__file__).parent / 'configs/ms3_merged_v1.json')
    parser.add_argument('--crosswalk', type=Path, help='Authority-reviewed mapping; missing/unreviewed IDs remain quarantined')
    parser.add_argument('--log', type=Path, help='External timing log; must be outside the versioned output')
    parser.add_argument('--require-release', action='store_true', help='Return 2 after review export if legacy integration is blocked')
    args = parser.parse_args()
    if args.log and args.log.resolve().is_relative_to(args.out.resolve()):
        raise ValueError('Timing logs must stay outside reproducible data output')
    config = json.loads(args.config.read_text())
    crosswalk = pd.read_csv(args.crosswalk, dtype=str, keep_default_na=False) if args.crosswalk else None
    result = export_review(args.raw_dir, args.frozen_dir, args.out, config, crosswalk, args.log)
    print(json.dumps({k: result[k] for k in ('delivery_status', 'training_ready', 'split_counts', 'included_legacy_train', 'matrix_shapes')}, indent=2))
    return 2 if args.require_release and not result['training_ready'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
