import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest


from los_cox_data.furcast_data import AAC_FEATURES
from los_cox_deploy.scripts import predict_sample
from los_cox_deploy.prediction_schema import PredictionInput, PredictionOutput, RemainingStay
from los_cox_deploy.scripts.predict_sample import predict_animals, predict_validation_sample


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
            features[column] = 1 if column == 'intake_month' else 'sample'
    preprocessor = FakePreprocessor()

    result = predict_validation_sample(
        validation=features,
        preprocessor=preprocessor,
        model=FakeModel(),
        sample_size=2,
        prediction_day=14,
        horizon=30,
        grid_max=90,
    )

    assert preprocessor.n_rows == 2
    assert result.episode_id.tolist() == ['e2', 'e3']
    assert result.days_in_shelter.tolist() == [14, 14]
    assert {'p_adopt_next30', 'estimated_remaining_days', 'remaining_exceeds_prediction_window',
            'remaining_lower_bound_days'} <= set(result.columns)
    assert not {'p_still_next30', 'p_other_next30', 'tier'} & set(result.columns)


def test_main_writes_sample_prediction_csv(tmp_path, monkeypatch):
    input_dir = tmp_path / 'arrays'
    models_dir = tmp_path / 'models'
    output_root = tmp_path / 'results'
    input_dir.mkdir()
    models_dir.mkdir()

    features = pd.DataFrame({'episode_id': ['e1', 'e2', 'e3'], 'age_days_approx': [1, 2, 3]})
    for column in AAC_FEATURES:
        if column not in features:
            features[column] = 1 if column == 'intake_month' else 'sample'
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
    payload = json.loads(artifact.with_suffix('.json').read_text())
    assert set(payload) == {'inputs', 'predictions'}
    assert len(payload['inputs']) == len(payload['predictions']) == 2
    for request, output in zip(payload['inputs'], payload['predictions']):
        PredictionInput.model_validate(request)
        prediction = PredictionOutput.model_validate(output)
        assert prediction.episode_id == request['episode_id']
        assert set(output) == {'episode_id', 'days_in_shelter', 'horizon_days',
                               'p_adopt_next30', 'remaining_stay'}
    schemas = json.loads(artifact.with_suffix('.schema.json').read_text())
    assert set(schemas) == {'input', 'output'}
    assert 'p_adopt_next30' in schemas['output']['properties']


def sample_input(**overrides):
    return {
        'episode_id': 'sample',
        **{column: 'sample' for column in AAC_FEATURES},
        'age_days_approx': 100,
        'intake_month': 1,
        'days_in_shelter': 7,
        **overrides,
    }


@pytest.mark.parametrize('field,value', [
    ('days_in_shelter', -1), ('days_in_shelter', 61), ('days_in_shelter', 1.5),
    ('intake_month', 0), ('intake_month', 13), ('age_days_approx', -1),
    ('age_days_approx', float('nan')), ('episode_id', ''),
])
def test_input_schema_rejects_invalid_values(field, value):
    with pytest.raises(ValueError):
        PredictionInput.model_validate(sample_input(**{field: value}))


def test_predict_animals_conditions_on_actual_day_even_before_old_dashboard_minimum():
    class TimeVaryingModel:
        def predict_curves(self, X):
            survival = np.tile(np.exp(-0.001 * np.arange(91) ** 2), (len(X), 1))
            return 0.6 * (1 - survival), 0.4 * (1 - survival), survival

    request = PredictionInput.model_validate(sample_input())
    result = predict_animals([request], FakePreprocessor(), TimeVaryingModel())[0]
    expected = 0.6 * (1 - np.exp(-0.001 * (37 ** 2 - 7 ** 2)))
    assert result.p_adopt_next30 == pytest.approx(expected)
    assert result.days_in_shelter == 7
    assert result.remaining_stay.estimated_days == 21


def test_prediction_rejects_empty_batch_and_duplicate_episodes():
    request = PredictionInput.model_validate(sample_input())
    for inputs in ([], [request, request]):
        with pytest.raises(ValueError):
            predict_animals(inputs, FakePreprocessor(), FakeModel())


def test_output_schema_rejects_nonfinite_probability_and_inconsistent_stay():
    payload = {
        'episode_id': 'sample',
        'days_in_shelter': 14,
        'p_adopt_next30': float('nan'),
        'remaining_stay': {
            'estimated_days': 25,
            'exceeds_prediction_window': False,
            'lower_bound_days': None,
        },
    }
    with pytest.raises(ValueError):
        PredictionOutput.model_validate(payload)
    with pytest.raises(ValueError):
        RemainingStay(estimated_days=76, exceeds_prediction_window=True, lower_bound_days=76)


def test_predict_animals_accepts_nullable_intake_features():
    class MissingPreprocessor(FakePreprocessor):
        def transform(self, features):
            assert features.age_days_approx.isna().all()
            assert features.intake_condition.isna().all()
            return np.full((len(features), 1), 100.0)

    request = PredictionInput.model_validate(
        sample_input(age_days_approx=None, intake_condition=None))
    result = predict_animals([request], MissingPreprocessor(), FakeModel())
    assert len(result) == 1
    assert np.isfinite(result[0].p_adopt_next30)
