"""Bind deployment storage and input types to the maintained inference code."""

import io
import os
from pathlib import Path

from PIL import Image

from .artifacts import materialize

ROOT = Path(__file__).resolve().parents[3]


def load_breed(root):
    from breed_identification.predict import BreedPredictor

    predictor = BreedPredictor(root / "best_model.pth")

    def predict(data):
        with Image.open(io.BytesIO(data)) as image:
            return predictor.predict_image(image, top_k=3)
    return predict


def load_pawpularity(root):
    from pawpularity_baseline import PhotoPredictor

    predictor = PhotoPredictor(root, threads=2)

    def predict(data):
        with Image.open(io.BytesIO(data)) as image:
            return predictor.predict_image(image)
    return predict


def load_austin(root):
    from los_cox.artifacts import load_artifact
    from los_cox_deploy.prediction_schema import PredictionInput
    from server import make_predictor
    from artifacts import read_adoption_model

    cox_pair = (load_artifact(root / "train_fitted_preprocessor.joblib"),
                load_artifact(root / "M1.joblib"))
    predict = make_predictor(cox_pair, read_adoption_model(root / "lgbm"))
    sample_path = ROOT / "src/deploy/cloud-run/austin/sample_request.json"
    sample = PredictionInput.model_validate_json(sample_path.read_text())
    predict(sample)

    def run(body):
        record = PredictionInput.model_validate(body.model_dump())
        return predict(record).model_dump(mode="json")
    return run


def loader_for(model):
    load = {
        "breed": load_breed,
        "pawpularity": load_pawpularity,
        "austin": load_austin,
    }[model]

    def initialize():
        os.environ.setdefault("OMP_NUM_THREADS", "2")
        os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
        return load(materialize(model))
    return initialize
