import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from furcast_data import AAC_FEATURES
from scripts import predict_sample
from scripts.predict_sample import predict_validation_sample


class FakePreprocessor:
    def __init__(self):
        self.n_rows = None

    def transform(self, features):
        self.n_rows = len(features)
        return features[['age_days_approx']].to_numpy(dtype=float)


class FakeModel:
    def predict_curves(self, X):
        time = np.arange(91, dtype=float)
        rate = X[:, 0, None] / 1000
        survival = np.exp(-rate * time)
        adopt = 0.6 * (1 - survival)
        other = 0.4 * (1 - survival)
        return adopt, other, survival


def test_sample_predictions_use_risk_set_and_return_business_output_columns():
    features = pd.DataFrame({
        'episode_id': ['e1', 'e2', 'e3', 'e4', 'e5'],
        'time': [10, 14, 30, 50, 5],
        'event_type': [1, 0, 2, 0, 1],
        'age_days_approx': [1, 2, 3, 4, 5],
    })
    for column in AAC_FEATURES:
        if column not in features:
            features[column] = 'sample'
    preprocessor = FakePreprocessor()

    result = predict_validation_sample(
        validation=features,
        preprocessor=preprocessor,
        model=FakeModel(),
        sample_size=2,
        prediction_day=14,
        horizon=30,
        grid_max=90,
        d_min=12,
        d_max=60,
        tier_quantiles=[0.34, 0.67],
    )

    assert preprocessor.n_rows == 3
    assert result.episode_id.tolist() == ['e2', 'e3']
    assert result.prediction_day.tolist() == [14, 14]
    assert {'p_adopt_next30', 'p_still_next30', 'median_remaining', 'tier'} <= set(result.columns)


def test_main_writes_sample_prediction_csv(tmp_path, monkeypatch):
    input_dir = tmp_path / 'arrays'
    models_dir = tmp_path / 'models'
    output_root = tmp_path / 'results'
    input_dir.mkdir()
    models_dir.mkdir()

    features = pd.DataFrame({'episode_id': ['e1', 'e2', 'e3'], 'age_days_approx': [1, 2, 3]})
    for column in AAC_FEATURES:
        if column not in features:
            features[column] = 'sample'
    features.to_csv(input_dir / 'intake_features.csv', index=False)
    pd.DataFrame({
        'episode_id': ['e1', 'e2', 'e3'],
        'matrix_row': [0, 1, 2],
        'time': [10, 30, 50],
        'event_type': [1, 2, 0],
    }).to_csv(input_dir / 'labels_validation.csv', index=False)
    joblib.dump(FakePreprocessor(), input_dir / 'train_fitted_preprocessor.joblib')
    joblib.dump(FakeModel(), models_dir / 'M1.joblib')

    monkeypatch.setattr(predict_sample, 'CURRENT_ARRAYS_DIR', input_dir)
    monkeypatch.setattr(predict_sample, 'RESULTS_DIR', output_root)
    monkeypatch.setattr(predict_sample, 'load_config', lambda _: {
        'decision_horizon_h': 30,
        'curve_grid_max': 90,
        'dashboard_min_days': 12,
        'dashboard_max_days': 60,
        'tier_quantiles': [0.34, 0.67],
    })

    result = predict_sample.main([
        '--models-dir', str(models_dir),
        '--sample-size', '2',
        '--days-in-shelter', '14',
    ])
    artifact = output_root / 'product_v1' / 'sample_predictions.csv'

    assert artifact.is_file()
    assert len(pd.read_csv(artifact)) == 2
    assert result.episode_id.tolist() == ['e2', 'e3']
