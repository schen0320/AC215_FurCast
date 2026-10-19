"""Write a small, reproducible validation-sample prediction artifact with the fitted CS-Cox model."""
import argparse
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from furcast_data import AAC_FEATURES  # noqa: E402
from src.paths import CURRENT_ARRAYS_DIR, RESULTS_DIR, load_config  # noqa: E402
from src.product_outputs import assign_tier, product_outputs  # noqa: E402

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
    d_min: int,
    d_max: int,
    tier_quantiles,
) -> pd.DataFrame:
    """Predict the validation risk set for cohort-relative tiers, then return a small sample."""
    if prediction_day < 0 or prediction_day + horizon > grid_max:
        raise ValueError(f'prediction_day + horizon must be within the 0..{grid_max} day curve grid')

    event = validation.event_type.to_numpy(dtype=int)
    time = validation.time.to_numpy(dtype=float)
    at_risk = ((event == 0) & (time >= prediction_day)) | ((event != 0) & (time > prediction_day))
    eligible = validation.loc[at_risk].reset_index(drop=True)
    if sample_size < 1 or sample_size > len(eligible):
        raise ValueError(f'sample_size must be between 1 and {len(eligible)} for this validation risk set')

    transformed = preprocessor.transform(eligible.loc[:, AAC_FEATURES])
    if sparse.issparse(transformed):
        transformed = transformed.toarray()
    transformed = np.asarray(transformed, dtype=float)
    cif_adopt, cif_other, _ = model.predict_curves(transformed)
    prediction_origin = 0 if prediction_day < d_min else prediction_day
    days = np.full(len(eligible), prediction_origin, dtype=int)
    outputs = product_outputs(cif_adopt, cif_other, days, h=horizon, grid_max=grid_max)
    outputs['tier'] = assign_tier(
        outputs['p_still_next30'].to_numpy(), np.full(len(eligible), prediction_day),
        tier_quantiles, d_min, d_max)

    result = pd.concat(
        [eligible.loc[:, ['episode_id', *DISPLAY_FEATURES]].reset_index(drop=True),
         outputs.reset_index(drop=True)],
        axis=1,
    )
    result.insert(1, 'prediction_day', prediction_day)
    return result.head(sample_size)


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
    decisions_path = RESULTS_DIR / 'product_v1' / 'decisions.json'
    decisions = json.loads(decisions_path.read_text()) if decisions_path.exists() else {}
    d_min = int(decisions.get('dashboard_min_days', config['dashboard_min_days']))
    d_max = int(decisions.get('dashboard_max_days', config['dashboard_max_days']))

    validation = load_validation_features(args.input_dir)
    preprocessor = joblib.load(args.input_dir / 'train_fitted_preprocessor.joblib')
    model = joblib.load(args.models_dir / 'M1.joblib')
    predictions = predict_validation_sample(
        validation=validation,
        preprocessor=preprocessor,
        model=model,
        sample_size=args.sample_size,
        prediction_day=args.days_in_shelter,
        horizon=horizon,
        grid_max=grid_max,
        d_min=d_min,
        d_max=d_max,
        tier_quantiles=config['tier_quantiles'],
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(args.output, index=False)
    print(f'Wrote {len(predictions)} sample predictions to {args.output}')
    return predictions


if __name__ == '__main__':
    main()
