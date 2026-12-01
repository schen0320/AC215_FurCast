"""Deterministic fixture processes for transport tests."""

import os
import time

from furcast_serving.http import event
from furcast_serving.service import InvalidRow, create_app

MODEL = os.environ["FIXTURE_MODEL"]
AUSTIN_TIMEOUT_AGE_DAYS = os.environ.get("FIXTURE_AUSTIN_TIMEOUT_AGE_DAYS")


def load():
    def predict(value):
        started = time.monotonic()
        if MODEL == "breed":
            return {
                "model_name": "fixture", "model_version": "fixture", "model_sha256": "0" * 64,
                "dataset_version": f"fixture-bytes-{len(value)}",
                "predictions": [
                    {"breed": "candidate-a", "probability": 0.8},
                    {"breed": "candidate-b", "probability": 0.1},
                    {"breed": "candidate-c", "probability": 0.1},
                ],
                "assessment": {
                    "status": "candidate", "is_uncertain": False, "requires_human_review": False,
                    "display_label": None, "reason_codes": [], "top1_probability": 0.8, "top1_margin": 0.7,
                    "policy": {"version": "fixture", "min_top1_probability": 0.65, "min_top1_margin": 0.2},
                },
            }
        if MODEL == "adoption-speed":
            if value.row == 1000:
                raise InvalidRow()
            time.sleep(0.2)
            event("fixture_window", start=started, end=time.monotonic())
            return {"split": value.split, "matrix_row": value.row, "p_slow": 0.7,
                    "threshold": 0.5, "predicted_slow": 1}
        if MODEL == "pawpularity":
            time.sleep(float(os.environ.get("FIXTURE_DELAY", "0.2")))
            event("fixture_window", start=started, end=time.monotonic())
            return {"pawpularity_prediction_raw": 55.0, "display_score_1_100": 55.0, "meaning": "fixture"}
        if AUSTIN_TIMEOUT_AGE_DAYS is not None and value.age_days_approx == int(AUSTIN_TIMEOUT_AGE_DAYS):
            time.sleep(3)
        return {"episode_id": value.episode_id, "days_in_shelter": value.days_in_shelter, "horizon_days": 30,
                "p_adopt_next30": 0.6, "remaining_stay": {"statistic": "median", "endpoint": "any_exit",
                "estimated_days": 14, "exceeds_prediction_window": False, "lower_bound_days": None}}
    return predict


app = create_app(MODEL, load)
