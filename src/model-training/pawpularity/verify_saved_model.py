"""Check exported inference against recorded validation predictions (no test use)."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error


def verify(artifacts, bundle):
    artifacts, bundle = Path(artifacts).resolve(), Path(bundle).resolve()
    report = json.loads((artifacts/'metrics.json').read_text())
    for name, expected in report['artifact_sha256'].items():
        with (artifacts/name).open('rb') as f:
            assert hashlib.file_digest(f, 'sha256').hexdigest() == expected, name
    predictions = pd.read_csv(artifacts/'validation_predictions.csv', dtype={'Id': str})
    y = predictions.Pawpularity.to_numpy()
    pred = predictions.prediction_raw.to_numpy()
    assert abs(np.sqrt(mean_squared_error(y, pred))-report['selected_validation']['rmse']) < 1e-10
    assert abs(mean_absolute_error(y, pred)-report['selected_validation']['mae']) < 1e-10
    with np.load(artifacts/'features.npz', allow_pickle=False) as f, np.load(artifacts/'head.npz', allow_pickle=False) as h:
        z = f['validation'].copy()
        z -= h['mean'].astype(z.dtype)
        z /= h['scale'].astype(z.dtype)
        restored = z.astype(np.float64) @ h['coef'] + h['intercept']
        cached_error = float(np.max(np.abs(restored-pred)))
        assert cached_error < 1e-8, cached_error
        assert np.array_equal(f['validation_ids'], predictions.Id.to_numpy())
    checks = []
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(bundle/'Pawpularity_Photos_300.zip') as photos:
        for index, ident in enumerate(predictions.Id.head(3)):
            image = Path(tmp)/f'{index}.jpg'
            image.write_bytes(photos.read(f'validation/{ident}.jpg'))
            command = [sys.executable, str(Path(__file__).with_name('pawpularity_baseline.py')),
                       'predict', '--artifacts', str(artifacts), '--image', str(image), '--prepared']
            output = json.loads(subprocess.check_output(command, text=True))
            error = abs(output['pawpularity_prediction_raw']-pred[index])
            assert error < 1e-4, error  # Batch-size floating-point tolerance.
            checks.append({'validation_row_index': index, 'absolute_difference': error})
    result = {'status': 'passed', 'saved_encoder_head_inference': checks,
              'validation_metrics_recomputed': True,
              'all_validation_cached_predictions_max_abs_difference': cached_error,
              'test_evaluated': False}
    (artifacts/'verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', required=True)
    parser.add_argument('--bundle', required=True)
    args = parser.parse_args()
    verify(args.artifacts, args.bundle)
