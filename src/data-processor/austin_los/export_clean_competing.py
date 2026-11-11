"""Export a matched C bundle from frozen current and already-clean legacy B.

No raw cleaning, episode pairing, current relabeling or model training is run.
Without supplied identity evidence, stop before fitting and keep B unassigned.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import time

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from los_cox_data.export_merged_competing import (
    LABEL_COLUMNS, MS2_COMMIT, SPLITS, deterministic_sparse_npz, load_frozen,
    sha256, verify_active_labels, verify_frozen_eval, write_json,
)
from los_cox_data.furcast_data import AAC_FEATURES, CURRENT_CUTOFFS, feature_guard
from los_cox_data.merged_episodes import apply_identity_review
from los_cox_data.train_only_preprocessing import fit_competing_preprocessor


DATASET_VERSION = 'austin_current_legacy_competing_v1'


def verify_clean_inputs(legacy_dir, frozen_dir, history_path, config):
    """Pin the already-verified source inventories; never acquire newer records."""
    if config['source_ms2_commit'] != MS2_COMMIT:
        raise ValueError('Expected the fixed MS2 source commit')
    result = {}
    for role, root in [('legacy', Path(legacy_dir)), ('frozen', Path(frozen_dir))]:
        expected = config['inputs'][role]
        actual = {p.name for p in root.iterdir()}
        if actual != set(expected):
            raise ValueError(f'{role}: source inventory differs from its pinned version')
        result[role] = {}
        for name, value in sorted(expected.items()):
            path = root / name
            if Path(name).name != name or path.is_symlink() or not path.is_file():
                raise ValueError(f'{role}: expected regular source file')
            observed = {'size': path.stat().st_size, 'sha256': sha256(path)}
            if any(observed[k] != value[k] for k in observed):
                raise ValueError(f'{role}: source size/SHA differs: {name}')
            result[role][name] = observed
    path = Path(history_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Expected the saved current history reference file')
    result['history'] = {'size': path.stat().st_size, 'sha256': sha256(path)}
    if result['history'] != config['inputs']['history']:
        raise ValueError('History reference size/SHA differs from pinned version')
    return result


def read_identity_inputs(links, evidence):
    """Consume provided identity claims; file presence is not independent proof."""
    if (links is None) != (evidence is None):
        raise ValueError('Identity links and evidence must be supplied together')
    if links is None:
        return None, None
    links, evidence = Path(links), Path(evidence)
    if any(p.is_symlink() or not p.is_file() for p in (links, evidence)):
        raise ValueError('Identity inputs must be regular files')
    basis = json.loads(evidence.read_text())
    if not isinstance(basis, dict) or any(not isinstance(basis.get(k), str) or not basis[k].strip()
                                          for k in ('basis', 'reference')):
        raise ValueError('Identity evidence needs a specific basis and source reference')
    payload = links.read_bytes()
    if basis.get('identity_links_sha256') != hashlib.sha256(payload).hexdigest():
        raise ValueError('Identity evidence is not bound to these links SHA-256')
    table = pd.read_csv(io.BytesIO(payload), dtype=str, keep_default_na=False)
    required = ['legacy_animal_id', 'current_animal_id', 'status']
    if list(table.columns) != required:
        raise ValueError('Identity link columns must be legacy_animal_id,current_animal_id,status')
    if any(table[c].ne(table[c].str.strip()).any() for c in required):
        raise ValueError('Identity strings must not need whitespace normalization')
    return table, {**basis, 'independent_identity_verification_performed_by_exporter': False,
                   'interpretation': 'Provided identity basis; no per-animal reviews are invented by this exporter'}


def _validate_legacy(labels):
    required = {'source_dataset', 'outcome_time', 'duration_days_snapshot', 'censor_cutoff'}
    if not required.issubset(labels.columns):
        raise ValueError('Legacy source lacks observed-event provenance columns')
    if labels.empty or not labels.split.eq('unassigned').all():
        raise ValueError('Source legacy must be nonempty and remain entirely unassigned')
    if not labels.source_dataset.eq('austin_legacy').all() or not labels.event_type.isin([1, 2]).all():
        raise ValueError('Legacy source must contain observed legacy events 1/2 only')
    if labels.animal_id.ne(labels.animal_id.str.strip()).any():
        raise ValueError('Original legacy IDs must not need normalization')
    for col in ('prediction_time', 'outcome_time'):
        if not labels[col].str.contains(r'(?:Z|[+-]\d{2}:\d{2})$', regex=True).all():
            raise ValueError('Legacy event times must carry explicit UTC offsets')
    start = pd.to_datetime(labels.prediction_time, utc=True, format='mixed', errors='raise')
    end = pd.to_datetime(labels.outcome_time, utc=True, format='mixed', errors='raise')
    elapsed = (end - start).dt.total_seconds() / 86400
    if not np.isfinite(elapsed).all() or elapsed.lt(0).any():
        raise ValueError('Observed legacy exits must follow intake')
    if not np.allclose(elapsed, pd.to_numeric(labels.duration_days_snapshot), rtol=0, atol=1e-9):
        raise ValueError('Legacy retained elapsed duration differs from its event times')
    if not np.allclose(np.maximum(elapsed, 0.5), labels.time, rtol=0, atol=1e-9):
        raise ValueError('Legacy label differs from its retained 0.5-day floor')
    cutoff = pd.Timestamp(CURRENT_CUTOFFS['train']).tz_convert('UTC')
    if start.gt(cutoff).any() or end.gt(cutoff).any():
        raise ValueError('Legacy candidate is outside the existing train time boundary')


def _loader_check(root):
    from los_cox import data_io
    previous = data_io.SRC, data_io.FEATURES
    data_io.SRC, data_io.FEATURES = root, root / 'intake_features.csv'
    try:
        train, validation = data_io.load_train_validation()
        test = data_io.load_split('test')
        return {'reader': 'los_cox.data_io.load_train_validation + load_split(test)',
                'matrix_shapes': {name: list(item[0].shape) for name, item in
                                  zip(SPLITS, (train, validation, test))},
                'binding': 'temporary validation-process bindings restored afterwards',
                'model_training_or_scoring': False}
    finally:
        data_io.SRC, data_io.FEATURES = previous


def export_training_bundle(legacy_dir, frozen_dir, history_path, out_dir, *, config,
                           identity_links=None, identity_evidence=None):
    """Return a preflight report, or atomically publish a complete new C bundle.

    Supplied identity links are a gate input, not evidence created by this code.
    No safe legacy training rows means no fit, no output directory and no C target.
    """
    from los_cox.data_io import load_aligned_feature_labels

    legacy_dir, frozen_dir, history_path, out = map(Path, (legacy_dir, frozen_dir, history_path, out_dir))
    if out.exists() or out.is_symlink():
        raise ValueError('Output already exists; choose a new directory')
    source_paths = [legacy_dir.resolve(), frozen_dir.resolve(), history_path.parent.resolve()]
    if any(out.resolve().is_relative_to(p) or p.is_relative_to(out.resolve()) for p in source_paths):
        raise ValueError('Output must not overlap source directories')
    before = verify_clean_inputs(legacy_dir, frozen_dir, history_path, config)
    table, evidence = read_identity_inputs(identity_links, identity_evidence)
    features_legacy, labels_legacy, _ = load_aligned_feature_labels(legacy_dir)
    _validate_legacy(labels_legacy)
    features_current, current, frozen = load_frozen(frozen_dir)
    if features_current.episode_id.isin(features_legacy.episode_id).any():
        raise ValueError('Current and legacy episode IDs collide')
    history = pd.read_csv(history_path, dtype={'episode_id': str, 'animal_id': str})
    needed = {'episode_id', 'animal_id', 'prediction_time', 'outcome_time', 'split', 'reference_only_not_new_label'}
    if not needed.issubset(history.columns) or not history.split.eq('excluded').all() or not history.reference_only_not_new_label.eq(True).all():
        raise ValueError('History rows must be explicitly excluded reference-only records')
    reference = pd.concat([current, history], ignore_index=True, sort=False)
    candidate = labels_legacy.copy()
    candidate['candidate_eligible'] = True  # Already-clean observed candidates; not an identity review.
    assignment, identity = apply_identity_review(candidate, reference, table)
    # The old helper's reviewed-state boolean is not independent evidence.
    identity['all_candidate_ids_have_supplied_identity_resolution'] = identity.pop('cross_source_identity_verified')
    identity['unresolved_identity_rows'] = int(assignment.identity_review_status.eq('unreviewed').sum())
    identity['evaluation_overlap_count_scope'] = 'Only supplied identity resolutions are compared; zero with unresolved IDs is not evidence of zero shared animals'
    accepted = assignment.split.eq('train')
    assignment.loc[~accepted, 'split'] = 'unassigned'
    extra = assignment.loc[accepted].sort_values('episode_id', kind='stable').copy()
    extra['animal_id'] = extra.canonical_animal_id
    report = {
        'dataset_version': DATASET_VERSION, 'source_ms2_commit': MS2_COMMIT,
        'status': 'needs_identity_rule' if table is None else 'no_safe_legacy_train',
        'training_ready': False, 'included_legacy_train': len(extra),
        'legacy_source_rows': len(labels_legacy),
        'legacy_assignment_counts': {str(k): int(v) for k, v in assignment.split.value_counts().items()},
        'identity': identity, 'identity_evidence': evidence,
        'preprocessor_fit_called': False, 'new_C_artifact_generated': False,
        'model_training_executed': False, 'legacy_source_modified': False,
        'input_fingerprints': before,
        'observed_exit_selection_bias': {
            'present': True, 'scope': 'Legacy candidates are cohort-eligible observed exits before the train boundary; not all intake episodes',
            'unmatched_outcome_policy': 'Not still-in-care evidence; no new censor labels are created',
            'generalization_to_all_legacy_intakes_established': False},
        'feature_information_loss': 'Legacy primary breed/color remain missing; raw descriptors stay in the source B provenance',
        'current_history_reference_rows': len(history),
        'history_used_as_training_rows': False,
    }
    if extra.empty:
        report['inputs_unchanged_after'] = before == verify_clean_inputs(legacy_dir, frozen_dir, history_path, config)
        if not report['inputs_unchanged_after']:
            raise ValueError('Source changed during preflight')
        return report
    train = pd.concat([frozen['train'], extra.reindex(columns=LABEL_COLUMNS)], ignore_index=True)
    train['matrix_row'] = np.arange(len(train))
    frames = {'train': train, 'validation': frozen['validation'], 'test': frozen['test']}
    active = pd.concat([frame.assign(split=name) for name, frame in frames.items()], ignore_index=True)
    verify_active_labels(active)
    all_features = pd.concat([features_current, features_legacy], ignore_index=True)
    ordered = all_features.set_index('episode_id').loc[active.episode_id, AAC_FEATURES].reset_index()
    feature_guard(ordered.columns.drop('episode_id'), 'austin')
    processor, matrices = fit_competing_preprocessor(ordered, active[['episode_id', 'animal_id', 'split']])
    # Stage beside the requested destination for an atomic same-filesystem rename.
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.austin-bundle-', dir=out.parent) as temporary:
        staged = Path(temporary) / 'data'
        staged.mkdir()
        names = processor.get_feature_names_out().tolist()
        for name, frame in frames.items():
            matrix = deterministic_sparse_npz(staged / f'X_{name}.npz', matrices[name])
            if matrix.shape != (len(frame), len(names)) or not np.array_equal(frame.matrix_row, np.arange(len(frame))):
                raise ValueError('Matrix, labels and feature names are not aligned')
            if name in ('validation', 'test'):
                shutil.copyfile(frozen_dir / f'labels_{name}.csv', staged / f'labels_{name}.csv')
            else:
                frame[LABEL_COLUMNS].to_csv(staged / 'labels_train.csv', index=False)
            # Full transform check uses only the already fitted processor.
            transformed = sparse.csr_matrix(processor.transform(ordered.loc[active.split.eq(name).to_numpy(), AAC_FEATURES]))
            delta = transformed - matrix
            if not np.isfinite(transformed.data).all() or (delta.nnz and float(np.abs(delta.data).max()) > 1e-12):
                raise ValueError('Saved matrix differs from its companion processor')
        joblib.dump(processor, staged / 'train_fitted_preprocessor.joblib', compress=0)
        write_json(staged / 'feature_names.json', names)
        all_features.to_csv(staged / 'intake_features.csv', index=False)
        # Preserve every current master row; annotate legacy with raw/canonical lineage.
        legacy_master = assignment.copy()
        legacy_master['animal_id'] = legacy_master.canonical_animal_id
        pd.concat([current, legacy_master], ignore_index=True, sort=False).to_csv(staged / 'labels_and_splits.csv', index=False)
        assignment.to_csv(staged / 'legacy_assignment.csv', index=False)
        shutil.copyfile(identity_links, staged / 'identity_links.csv')
        if sha256(staged / 'identity_links.csv') != evidence['identity_links_sha256']:
            raise ValueError('Identity links changed after evidence validation')
        write_json(staged / 'identity_evidence.json', evidence)
        write_json(staged / 'input_manifest.json', {'source_ms2_commit': MS2_COMMIT, 'files': before})
        frozen_check = verify_frozen_eval(frozen_dir, staged)
        loader = _loader_check(staged)
        if before != verify_clean_inputs(legacy_dir, frozen_dir, history_path, config):
            raise ValueError('Source changed while exporting')
        report.update(status='exported_legacy_training_bundle', training_ready=True,
            preprocessor_fit_called=True, new_C_artifact_generated=True,
            fit_scope='approved current+legacy train only; validation/test transform only',
            fit_episode_count=len(train), fit_episode_membership_sha256=hashlib.sha256('\n'.join(train.episode_id).encode()).hexdigest(),
            feature_inputs=AAC_FEATURES, feature_columns=len(names),
            split_counts={k: len(v) for k, v in frames.items()}, frozen_eval=frozen_check,
            actual_training_loader=loader, new_preprocessor_requires_new_model=True,
            new_p99_or_split_threshold_fitted=False, inputs_unchanged_after=True)
        write_json(staged / 'audit.json', report)
        write_json(staged / 'artifact_manifest.json', {'schema_version': 1, 'files': {
            p.name: {'size': p.stat().st_size, 'sha256': sha256(p)} for p in sorted(staged.iterdir()) if p.is_file()}})
        if out.exists() or out.is_symlink():
            raise ValueError('Destination appeared during export; refusing overwrite')
        staged.rename(out)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--legacy-dir', type=Path, required=True)
    parser.add_argument('--frozen-dir', type=Path, required=True)
    parser.add_argument('--history', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--identity-links', type=Path)
    parser.add_argument('--identity-evidence', type=Path)
    parser.add_argument('--config', type=Path, default=Path(__file__).parent / 'configs/clean_competing_v1.json')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    roots = [p.resolve() for p in (args.legacy_dir, args.frozen_dir, args.history.parent, args.out)]
    report_path = args.report.resolve()
    if args.report.is_symlink() or report_path.exists() or any(report_path.is_relative_to(p) for p in roots):
        raise ValueError('Report must be a new external file outside inputs/output')
    started = time.monotonic()
    result = export_training_bundle(args.legacy_dir, args.frozen_dir, args.history, args.out,
        config=json.loads(args.config.read_text()), identity_links=args.identity_links,
        identity_evidence=args.identity_evidence)
    report_value = {'result': result, 'wall_seconds': round(time.monotonic() - started, 3)}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as handle:
        handle.write(json.dumps(report_value, indent=2, sort_keys=True, ensure_ascii=False,
                                allow_nan=False) + '\n')
    print(json.dumps({k: result[k] for k in ['status', 'training_ready', 'included_legacy_train',
        'legacy_assignment_counts', 'preprocessor_fit_called', 'new_C_artifact_generated']}, indent=2))
    return 0 if result['training_ready'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
