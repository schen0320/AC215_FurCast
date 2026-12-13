"""Write a small, reproducible validation-sample prediction artifact with the fitted CS-Cox model."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse



from los_cox_data.furcast_data import AAC_FEATURES  # noqa: E402
from los_cox.paths import CURRENT_ARRAYS_DIR, RESULTS_DIR, load_config  # noqa: E402
from los_cox_deploy.prediction_schema import PredictionInput, PredictionOutput  # noqa: E402
from los_cox_deploy.product_outputs import prediction_outputs  # noqa: E402

DISPLAY_FEATURES = (
    'species', 'intake_type', 'intake_condition', 'sex_at_intake',
    'breed_at_intake', 'color_at_intake', 'age_days_approx', 'intake_month',
)


def load_validation_features(input_dir: Path) -> pd.DataFrame:
    """Load validation rows; labels are used only to identify the landmark risk set."""
    labels_path = input_dir / 'labels_validation.csv'
    features_path = input_dir / 'intake_features.csv'
    labels = pd.read_csv(labels_path, usecols=['episode_id', 'matrix_row', 'time', 'event_type'])
    features = pd.read_csv(features_path)
    missing = sorted(set(('episode_id', *AAC_FEATURES)) - set(features.columns))
    if missing:
        raise ValueError(f'{features_path} is missing required intake columns: {missing}')
    if labels.episode_id.duplicated().any() or features.episode_id.duplicated().any():
        raise ValueError('episode_id must be unique in validation labels and intake features')
    ordered_labels = labels.sort_values('matrix_row')
    if not np.array_equal(ordered_labels.matrix_row.to_numpy(), np.arange(len(ordered_labels))):
        raise ValueError('validation matrix_row must be contiguous from 0 and match the frozen matrix order')
    validation = (ordered_labels
                  .merge(features, on='episode_id', how='left', validate='one_to_one', indicator=True))
    if not validation._merge.eq('both').all():
        raise ValueError('Some validation episode ids have no matching intake features')
    return validation.drop(columns='_merge').reset_index(drop=True)


def predict_validation_sample(
    validation: pd.DataFrame,
    preprocessor,
    model,
    sample_size: int,
    prediction_day: int,
    horizon: int,
    grid_max: int,
) -> pd.DataFrame:
    """Select an observed validation risk set, then predict using intake features only."""
    if horizon != 30 or grid_max != 90:
        raise ValueError('sample prediction requires a 30-day horizon on the 0..90 day grid')
    if prediction_day < 0 or prediction_day + horizon > grid_max:
        raise ValueError(f'prediction_day + horizon must be within the 0..{grid_max} day curve grid')

    event = validation.event_type.to_numpy(dtype=int)
    time = validation.time.to_numpy(dtype=float)
    at_risk = ((event == 0) & (time >= prediction_day)) | ((event != 0) & (time > prediction_day))
    eligible = validation.loc[at_risk].reset_index(drop=True)
    if sample_size < 1 or sample_size > len(eligible):
        raise ValueError(f'sample_size must be between 1 and {len(eligible)} for this validation risk set')

    sample = eligible.head(sample_size).loc[:, ['episode_id', *DISPLAY_FEATURES]].copy()
    sample['days_in_shelter'] = prediction_day
    records = sample.astype(object).where(sample.notna(), None).to_dict('records')
    inputs = [PredictionInput.model_validate(record) for record in records]
    predictions = predict_animals(inputs, preprocessor, model)
    rows = []
    for request, prediction in zip(inputs, predictions):
        remaining = prediction.remaining_stay
        rows.append({
            **request.model_dump(),
            'horizon_days': prediction.horizon_days,
            'p_adopt_next30': prediction.p_adopt_next30,
            'estimated_remaining_days': remaining.estimated_days,
            'remaining_exceeds_prediction_window': remaining.exceeds_prediction_window,
            'remaining_lower_bound_days': remaining.lower_bound_days,
        })
    return pd.DataFrame(rows)


def predict_animals(inputs: list[PredictionInput], preprocessor, model) -> list[PredictionOutput]:
    """Predict current in-shelter episodes without reading any outcome labels."""
    if not inputs:
        raise ValueError('At least one prediction input is required')
    features = pd.DataFrame([request.model_dump() for request in inputs])
    if features.episode_id.duplicated().any():
        raise ValueError('episode_id must be unique in a prediction batch')
    model_features = features.loc[:, AAC_FEATURES]
    model_features = model_features.where(model_features.notna(), np.nan)
    transformed = preprocessor.transform(model_features)
    if sparse.issparse(transformed):
        transformed = transformed.toarray()
    transformed = np.asarray(transformed, dtype=float)
    cif_adopt, cif_other, _ = model.predict_curves(transformed)
    return prediction_outputs(
        features.episode_id, cif_adopt, cif_other, features.days_in_shelter.to_numpy(),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=CURRENT_ARRAYS_DIR)
    parser.add_argument('--models-dir', type=Path, default=RESULTS_DIR / 'product_v1' / 'models')
    parser.add_argument('--output', type=Path, default=RESULTS_DIR / 'product_v1' / 'sample_predictions.csv')
    parser.add_argument('--sample-size', type=int, default=5)
    parser.add_argument('--days-in-shelter', type=int, default=14)
    parser.add_argument('--config', type=Path, default=None)
    args = parser.parse_args(argv)

    config = load_config(args.config)
    horizon = int(config['decision_horizon_h'])
    grid_max = int(config['curve_grid_max'])
    if horizon != 30 or grid_max != 90:
        raise ValueError('sample prediction currently requires a 30-day horizon on the 0..90 day grid')
    validation = load_validation_features(args.input_dir)
    from los_cox.artifacts import load_artifact

    preprocessor = load_artifact(args.input_dir / 'train_fitted_preprocessor.joblib')
    model = load_artifact(args.models_dir / 'M1.joblib')
    predictions = predict_validation_sample(
        validation=validation,
        preprocessor=preprocessor,
        model=model,
        sample_size=args.sample_size,
        prediction_day=args.days_in_shelter,
        horizon=horizon,
        grid_max=grid_max,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(args.output, index=False)
    records = predictions.astype(object).where(predictions.notna(), None).to_dict('records')
    inputs, outputs = [], []
    for row in records:
        inputs.append(PredictionInput.model_validate(
            {key: row[key] for key in PredictionInput.model_fields}).model_dump(mode='json'))
        outputs.append(PredictionOutput(
            episode_id=row['episode_id'],
            days_in_shelter=row['days_in_shelter'],
            p_adopt_next30=row['p_adopt_next30'],
            remaining_stay={
                'estimated_days': None if row['estimated_remaining_days'] is None else int(row['estimated_remaining_days']),
                'exceeds_prediction_window': row['remaining_exceeds_prediction_window'],
                'lower_bound_days': None if row['remaining_lower_bound_days'] is None else int(row['remaining_lower_bound_days']),
            },
        ).model_dump(mode='json'))
    args.output.with_suffix('.json').write_text(json.dumps(
        {'inputs': inputs, 'predictions': outputs}, indent=2, allow_nan=False) + '\n')
    args.output.with_suffix('.schema.json').write_text(json.dumps({
        'input': PredictionInput.model_json_schema(),
        'output': PredictionOutput.model_json_schema(),
    }, indent=2, allow_nan=False) + '\n')
    print(f'Wrote {len(predictions)} sample predictions to {args.output}')
    return predictions


def cli():
    main()


if __name__ == '__main__':
    main()
