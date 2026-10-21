"""Load a saved model and predict one already-prepared profile."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
from scipy.sparse import load_npz

ROOT = Path(__file__).resolve().parent.parent.parent.parent
RESULTS = ROOT / "results/petfinder_adoption"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=RESULTS / "experiments/baseline_v1/models/baseline_model.joblib")
    parser.add_argument("--data-dir", type=Path, default=RESULTS / "preprocessing")
    parser.add_argument("--split", choices=["train", "validation", "test"], default="validation")
    parser.add_argument("--row", type=int, default=0)
    args = parser.parse_args()

    # Load learned weights and the saved classification threshold; do not fit again.
    bundle = joblib.load(args.model)
    model = bundle["model"]
    threshold = float(bundle["threshold"])

    # Inputs must use the same preprocessing and feature order as training.
    feature_names = json.loads((args.data_dir / "feature_names.json").read_text())
    if feature_names != bundle["feature_names"]:
        raise ValueError("Input feature order does not match the saved model.")
    matrix = load_npz(args.data_dir / f"X_{args.split}.npz").tocsr()
    if matrix.shape[1] != len(feature_names) or not 0 <= args.row < matrix.shape[0]:
        raise ValueError("Invalid feature count or row index.")
    x = matrix[args.row:args.row + 1]  # Keep the input two-dimensional: (1, 290).

    # Reject invalid values before calling the estimator.
    if not np.isfinite(x.data).all():
        raise ValueError("Input features must be finite.")

    # Extract the probability of class 1, then apply the saved threshold.
    positive_column = list(model.classes_).index(1)
    p_slow = float(model.predict_proba(x)[0, positive_column])
    result = {
        "split": args.split,
        "matrix_row": args.row,
        "p_slow": round(p_slow, 6),
        "threshold": round(threshold, 6),
        "predicted_slow": int(p_slow >= threshold),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
