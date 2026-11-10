"""Verify the published legacy table snapshot through Austin's B-layer reader."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from los_cox_data.export_merged_competing import sha256


def verify_legacy_schema(root):
    from los_cox.data_io import load_aligned_feature_labels

    root = Path(root)
    manifest = json.loads((root / 'artifact_manifest.json').read_text())
    expected = manifest['files']
    if set(p.name for p in root.iterdir()) != set(expected) | {'artifact_manifest.json'}:
        raise ValueError('Snapshot files differ from the artifact manifest')
    for name, fingerprint in expected.items():
        if Path(name).name != name:
            raise ValueError('Manifest names must be local filenames')
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Expected a regular snapshot file: {name}')
        if path.stat().st_size != fingerprint['size'] or sha256(path) != fingerprint['sha256']:
            raise ValueError(f'Snapshot size or SHA-256 differs: {name}')
    features, labels, metadata = load_aligned_feature_labels(root)
    schema = metadata['schema']
    if schema['dataset_version'] != 'austin_legacy_schema_v1' or schema['layer'] != 'B_cleaned_features_and_competing_labels':
        raise ValueError('Expected the independent legacy B-layer snapshot')
    if not labels.split.eq('unassigned').all() or not labels.event_type.isin([1, 2]).all():
        raise ValueError('Independent observed legacy rows must remain unassigned events 1/2')
    provenance = pd.read_csv(root / 'episode_provenance.csv', dtype=str, keep_default_na=False)
    if provenance.episode_id.tolist() != labels.episode_id.tolist() or not provenance.raw_animal_id.eq(labels.animal_id).all():
        raise ValueError('Provenance, labels and features lost their episode/ID alignment')
    intake = pd.to_datetime(labels.prediction_time, utc=True, format='mixed', errors='raise')
    exit_time = pd.to_datetime(labels.outcome_time, utc=True, format='mixed', errors='raise')
    duration = (exit_time - intake).dt.total_seconds() / 86400
    snapshot_duration = pd.to_numeric(labels.duration_days_snapshot, errors='raise')
    if not np.isfinite(duration).all() or duration.lt(0).any():
        raise ValueError('Observed exits must follow their intake')
    if not np.allclose(duration, snapshot_duration, rtol=0, atol=1e-9):
        raise ValueError('Observed time differs from the retained snapshot duration')
    if not np.allclose(np.maximum(duration, 0.5), labels.time, rtol=0, atol=1e-9):
        raise ValueError('Model time differs from the documented inherited floor')
    return {
        'status': 'passed', 'delivery_layer': 'B',
        'actual_reader': 'los_cox.data_io.load_aligned_feature_labels',
        'files_verified': len(expected) + 1, 'episode_rows': len(labels),
        'feature_columns': list(features.columns),
        'event_counts': {str(k): int(v) for k, v in labels.event_type.value_counts().items()},
        'split_counts': {str(k): int(v) for k, v in labels.split.value_counts().items()},
        'episode_order_and_raw_ids_equal': True,
        'time_order_and_inherited_floor_valid': True,
        'legacy_current_concatenated': False, 'legacy_added_to_formal_train': False,
        'matrix_validation_performed': False, 'training_readiness_assessed': False,
        'preprocessor_fit': False, 'model_executed': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify_legacy_schema(args.input), indent=2))


if __name__ == '__main__':
    main()
