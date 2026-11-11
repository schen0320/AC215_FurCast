"""Read-only verification of restored MS3 review artifacts; never fit or train."""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from los_cox_data.export_merged_competing import (LABEL_COLUMNS, read_labels, sha256,
                                                verify_active_labels, verify_frozen_eval)
from los_cox_data.furcast_data import AAC_FEATURES, feature_guard


def verify_artifacts(root, frozen_dir=None, verify_transformer=False):
    root = Path(root)
    manifest = json.loads((root / 'artifact_manifest.json').read_text())['files']
    actual = {p.name for p in root.iterdir() if p.is_file()}
    if actual != set(manifest) | {'artifact_manifest.json'} or any(
            p.is_symlink() or not p.is_file() for p in root.iterdir()):
        raise ValueError('Artifact inventory differs from the generated manifest')
    for name, expected in manifest.items():
        if Path(name).name != name:
            raise ValueError('Unsafe manifest filename')
        file = root / name
        if file.stat().st_size != expected['size'] or sha256(file) != expected['sha256']:
            raise ValueError(f'Artifact checksum mismatch: {name}')
    audit = json.loads((root / 'audit.json').read_text())
    names = json.loads((root / 'feature_names.json').read_text())
    features = pd.read_csv(root / 'intake_features.csv', dtype={'episode_id': str})
    feature_guard(features.columns.drop('episode_id'), 'austin')
    if features.episode_id.duplicated().any():
        raise ValueError('Duplicate feature episode')
    frames, matrices = {}, {}
    for split in ('train', 'validation', 'test'):
        labels = read_labels(root / f'labels_{split}.csv')
        matrix = sparse.load_npz(root / f'X_{split}.npz')
        if list(labels) != LABEL_COLUMNS or not np.array_equal(labels.matrix_row, np.arange(len(labels))):
            raise ValueError('Label schema or physical row order changed')
        if matrix.shape != (len(labels), len(names)) or not np.isfinite(matrix.data).all():
            raise ValueError('Invalid matrix dimensions or values')
        if matrix.shape != tuple(audit['matrix_shapes'][split]):
            raise ValueError('Matrix dimensions differ from audit')
        frames[split], matrices[split] = labels, matrix
    verify_active_labels(pd.concat([v.assign(split=k) for k, v in frames.items()], ignore_index=True))
    frozen = verify_frozen_eval(frozen_dir, root) if frozen_dir else None
    transformed = {}
    if verify_transformer:
        # Only use this option for the caller's trusted, hash-verified DVC version.
        processor = joblib.load(root / 'train_fitted_preprocessor.joblib')
        if processor.get_feature_names_out().tolist() != names:
            raise ValueError('Transformer feature names differ from manifest')
        index = features.set_index('episode_id')
        for split, labels in frames.items():
            n = min(32, len(labels))
            observed = sparse.csr_matrix(processor.transform(index.loc[labels.episode_id.iloc[:n], AAC_FEATURES]))
            difference = observed - matrices[split][:n]
            error = float(np.abs(difference.data).max()) if difference.nnz else 0.0
            if not np.isfinite(error) or error > 1e-12:
                raise ValueError('Transformer output does not match matrix row order/values')
            transformed[split] = {'rows': n, 'maximum_absolute_error': error}
    return {'status': 'passed', 'nfiles': len(actual), 'total_bytes': sum(p.stat().st_size for p in root.iterdir()),
            'all_manifest_hashes_match': True, 'frozen_eval': frozen,
            'matrix_shapes': {k: list(v.shape) for k, v in matrices.items()},
            'transformer_readability': transformed, 'transformer_fit_called': False,
            'training_ready': audit['training_ready'], 'delivery_status': audit['delivery_status'],
            'model_training_or_prediction_executed': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--frozen-dir', type=Path)
    p.add_argument('--verify-transformer', action='store_true', help='Read the trusted newly generated transformer')
    p.add_argument('--require-release', action='store_true')
    a = p.parse_args()
    result = verify_artifacts(a.input, a.frozen_dir, a.verify_transformer)
    print(json.dumps(result, indent=2))
    return 2 if a.require_release and not result['training_ready'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
