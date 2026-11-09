"""Export independent legacy B-layer tables from the verified PR #11 review.

No episode rebuilding, split assignment, transformer fitting or model execution.
The existing training module's public table reader validates the real output.
"""
import argparse
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd

from los_cox_data.export_merged_competing import sha256, write_json
from los_cox_data.furcast_data import AAC_FEATURES
from los_cox_data.legacy_schema_mapping import align_legacy_features

TARGET = 'results/austin_los/austin_legacy_schema_v1.dvc'
LABEL_FIELDS = ['episode_id', 'animal_id', 'source_dataset', 'prediction_time',
                'outcome_time', 'censor_cutoff', 'event_type', 'time',
                'event_cause_snapshot', 'duration_days_snapshot', 'status',
                'cohort_eligible', 'split', 'split_exclusion_reason']


def read_table(path):
    return pd.read_csv(path, dtype={'episode_id': str, 'animal_id': str,
                                   'raw_animal_id': str}, float_precision='round_trip')


def verify_sources(review, raw_dir, current, config):
    paths = {'review/' + n: (review / n, info) for n, info in config['review_files'].items()}
    paths['review/artifact_manifest.json'] = (review / 'artifact_manifest.json',
        {'sha256': config['review_manifest_sha256']})
    paths['raw/wter-evkm.json'] = (raw_dir / 'wter-evkm.json', config['raw_intakes'])
    paths['current/intake_features.csv'] = (current / 'intake_features.csv', config['current_features'])
    result = {}
    for role, (path, expected) in sorted(paths.items()):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Expected regular frozen input: {role}')
        value = {'size': path.stat().st_size, 'sha256': sha256(path)}
        if value['sha256'] != expected['sha256'] or (
                'size' in expected and value['size'] != expected['size']):
            raise ValueError(f'Input differs from the already verified snapshot: {role}')
        result[role] = value
    return result


def export_legacy_schema(review, raw_dir, current, out, config):
    from los_cox.data_io import load_aligned_feature_labels
    review, raw_dir, current, out = map(Path, (review, raw_dir, current, out))
    if out.exists() and any(out.iterdir()):
        raise ValueError('Choose a new or empty output; old targets are never overwritten')
    if any(out.resolve().is_relative_to(r.resolve()) or r.resolve().is_relative_to(out.resolve())
           for r in (review, raw_dir, current)):
        raise ValueError('Inputs and output must not overlap')
    before = verify_sources(review, raw_dir, current, config)
    source_labels = read_table(review / 'legacy_candidates.csv')
    if not pd.api.types.is_bool_dtype(source_labels.candidate_eligible):
        raise ValueError('Saved candidate eligibility must be explicit boolean values')
    labels = source_labels.loc[source_labels.candidate_eligible].copy()
    if labels.empty or labels.episode_id.duplicated().any():
        raise ValueError('Expected nonempty unique observed legacy candidates')
    if not labels.event_type.isin([1, 2]).all() or not np.isfinite(labels.time).all() or not labels.time.gt(0).all():
        raise ValueError('Independent export cannot invent unresolved/censored labels')
    if not labels.animal_id.eq(labels.raw_animal_id).all():
        raise ValueError('Saved IDs differ from raw identity; no conversion is authorized here')
    source_features = read_table(review / 'intake_features.csv')
    source_provenance = read_table(review / 'legacy_episode_provenance.csv')
    raw_intakes = json.loads((raw_dir / 'wter-evkm.json').read_bytes())
    current_features = read_table(current / 'intake_features.csv')
    features, provenance, mapping = align_legacy_features(
        source_features, labels, source_provenance, raw_intakes, current_features)
    labels['animal_id'] = labels.raw_animal_id
    labels['source_dataset'] = 'austin_legacy'
    labels['event_type'] = labels.event_type.astype(int)
    labels['split'] = 'unassigned'
    labels['split_exclusion_reason'] = 'independent_schema_delivery_not_assigned_to_training'
    out.mkdir(parents=True, exist_ok=True)
    features[['episode_id', *AAC_FEATURES]].to_csv(out / 'intake_features.csv', index=False)
    labels[LABEL_FIELDS].to_csv(out / 'labels_and_splits.csv', index=False)
    provenance.to_csv(out / 'episode_provenance.csv', index=False)
    shutil.copyfile(review / 'legacy_episode_provenance.csv', out / 'source_intake_provenance.csv')
    excluded = source_labels.loc[~source_labels.candidate_eligible,
        ['episode_id', 'animal_id', 'source_dataset', 'prediction_time', 'status', 'exclusion_reason']]
    excluded.to_csv(out / 'excluded_episodes.csv', index=False)
    schema = {
        'schema_version': 1, 'dataset_version': 'austin_legacy_schema_v1',
        'layer': 'B_cleaned_features_and_competing_labels',
        'schema_alignment_status': 'complete_with_explicit_missing_non_equivalent_fields',
        'intended_use': 'Independent legacy table reading, analysis and later approved data preparation',
        'recommended_dvc_target': TARGET, 'feature_columns': ['episode_id', *AAC_FEATURES],
        'label_columns': LABEL_FIELDS, 'feature_units': {'age_days_approx': 'days', 'intake_month': '1..12'},
        'label_units': {'time': 'elapsed days with inherited 0.5-day minimum',
                        'duration_days_snapshot': 'actual elapsed days'},
        'time_zone': 'America/Chicago; explicit UTC offsets retained in event timestamps',
        'missing_values': {'categorical': '__MISSING__', 'age_days_approx': 'empty CSV field / NaN'},
        'animal_id_conversion': 'none; exact original text retained',
        'legacy_current_concatenated': False, 'legacy_added_to_formal_train': False,
        'merged_training_status': 'not_performed_identity_correspondence_not_verified',
        'full_model_input_status': 'not_validated_layer_C_matrices_not_produced',
        'preprocessor_fit': False, 'model_training': False, 'service_deployment': False,
        'identity_evidence': {'team_statement': 'Muxin (Jupiter) states animal IDs are shared',
            'statement_source': 'Relayed by user on 2026-11-10',
            'evidence_type': 'team_information_not_independent_correspondence_verification',
            'verified_cross_source_identity': False, 'mapping_or_reviewed_status_fabricated': False,
            'frozen_formats': {'legacy': 'A followed by six digits', 'current': 'four/five-digit text'}},
        'mapping': mapping,
    }
    write_json(out / 'schema.json', schema)
    loaded_features, loaded_labels, read_metadata = load_aligned_feature_labels(out)
    if loaded_labels.episode_id.tolist() != labels.episode_id.tolist() or loaded_features.episode_id.tolist() != labels.episode_id.tolist():
        raise ValueError('Actual target reader changed episode alignment')
    if before != verify_sources(review, raw_dir, current, config):
        raise ValueError('Frozen sources changed while exporting')
    audit = {
        'status': 'schema_alignment_and_real_B_reader_passed',
        'schema_alignment_status': schema['schema_alignment_status'],
        'merged_training_status': schema['merged_training_status'],
        'full_model_input_status': schema['full_model_input_status'],
        'source_ms2_commit': config['source_ms2_commit'],
        'source_review_producer_commit': config['source_review_producer_commit'],
        'source_review_dvc_target': config['source_review_dvc_target'],
        'source_review_directory_md5': config['source_review_directory_md5'],
        'reused_verified_cleaning_and_pairing': True, 'full_pipeline_rebuilt': False,
        'source_fingerprints_before_after_equal': True, 'used_input_fingerprints': before,
        'source_legacy_intakes': len(raw_intakes), 'source_legacy_unique_episodes': len(source_labels),
        'exported_episode_rows': len(labels), 'feature_rows': len(features),
        'provenance_rows': len(provenance), 'all_raw_intake_provenance_rows': len(source_provenance),
        'excluded_unique_episodes': len(excluded),
        'exclusion_counts': {str(k): int(v) for k, v in excluded.exclusion_reason.value_counts().items()},
        'event_counts': {str(k): int(v) for k, v in labels.event_type.value_counts().items()},
        'split_counts': {'unassigned': len(labels)}, 'formal_train_added': 0,
        'mapping_summary': mapping, 'actual_reader': 'los_cox.data_io.load_aligned_feature_labels',
        'reader_metadata': read_metadata,
        'matrices_or_preprocessor_created': False, 'prediction_model_executed': False,
    }
    write_json(out / 'audit.json', audit)
    write_json(out / 'artifact_manifest.json', {'schema_version': 1,
        'files': {f.name: {'size': f.stat().st_size, 'sha256': sha256(f)}
                  for f in sorted(out.iterdir()) if f.is_file()}})
    return audit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--review-dir', type=Path, required=True)
    p.add_argument('--raw-dir', type=Path, required=True)
    p.add_argument('--current-dir', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--config', type=Path, default=Path(__file__).parent / 'configs/legacy_schema_v1.json')
    a = p.parse_args()
    result = export_legacy_schema(a.review_dir, a.raw_dir, a.current_dir, a.out,
                                  json.loads(a.config.read_text()))
    print(json.dumps({k: result[k] for k in ['status', 'schema_alignment_status', 'merged_training_status',
        'exported_episode_rows', 'excluded_unique_episodes', 'event_counts', 'formal_train_added']}, indent=2))


if __name__ == '__main__':
    main()
