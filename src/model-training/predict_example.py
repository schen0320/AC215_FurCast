"""Load a saved model and predict one already-prepared profile."""

import json
from pathlib import Path

import joblib
from scipy.sparse import load_npz

ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / "outputs/adoption_training/petfinder_20261018T192203259776Z/baseline_model.joblib"
DATA_DIR = ROOT / "Data_ingestion_and_preprocessing/FurCast_Data_Starter/results/petfinder_adoption"
ROW = 0  # Change this index to predict a different validation profile.


def main():
    # Load learned weights and the saved classification threshold; do not fit again.
    bundle = joblib.load(MODEL_PATH)
    model = bundle["model"]
    threshold = float(bundle["threshold"])

    # Inputs must use the same preprocessing and feature order as training.
    feature_names = json.loads((DATA_DIR / "feature_names.json").read_text())
    if feature_names != bundle["feature_names"]:
        raise ValueError("Input feature order does not match the saved model.")
    matrix = load_npz(DATA_DIR / "X_validation.npz").tocsr()
    if matrix.shape[1] != len(feature_names) or not 0 <= ROW < matrix.shape[0]:
        raise ValueError("Invalid feature count or row index.")
    x = matrix[ROW:ROW + 1]  # Keep the input two-dimensional: (1, 290).

    # Extract the probability of class 1, then apply the saved threshold.
    positive_column = list(model.classes_).index(1)
    p_slow = float(model.predict_proba(x)[0, positive_column])
    result = {
        "matrix_row": ROW,
        "p_slow": round(p_slow, 6),
        "threshold": round(threshold, 6),
        "predicted_slow": int(p_slow >= threshold),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
