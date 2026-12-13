"""Public response conversion; competing-risk calculations remain in training."""
import numpy as np

from los_cox.product_outputs import _days_vector, product_outputs
from los_cox_deploy.prediction_schema import PredictionOutput, RemainingStay


def prediction_outputs(episode_ids, cif_adopt, cif_other, d) -> list[PredictionOutput]:
    """Public 30-day adoption probability and median time remaining until any exit."""
    ids = list(episode_ids)
    outputs = product_outputs(cif_adopt, cif_other, d, h=30, grid_max=90)
    days = _days_vector(d, len(outputs))
    if len(ids) != len(outputs):
        raise ValueError('episode ids must match the number of curves')
    predictions = []
    for episode_id, day, row in zip(ids, days, outputs.to_dict('records')):
        if not np.isfinite(row['p_adopt_next30']):
            raise ValueError(f'Conditional prediction unavailable for episode {episode_id}: negligible survival at day {day}')
        beyond_window = bool(row['remaining_censored'])
        remaining = RemainingStay(
            estimated_days=None if beyond_window else int(row['median_remaining']),
            exceeds_prediction_window=beyond_window,
            lower_bound_days=int(90 - day) if beyond_window else None,
        )
        predictions.append(PredictionOutput(
            episode_id=episode_id,
            days_in_shelter=int(day),
            p_adopt_next30=float(row['p_adopt_next30']),
            remaining_stay=remaining,
        ))
    return predictions
