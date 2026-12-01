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

    predictor = PreparedPredictor(args.model, args.data_dir)
    print(json.dumps(predictor.predict(args.split, args.row), indent=2))


class InvalidPreparedRow(ValueError):
    pass


class PreparedPredictor:
    """Apply the fitted estimator to rows in saved preprocessing matrices."""

    def __init__(self, model_path, data_dir):
        bundle = joblib.load(model_path)
        self.model = bundle["model"]
        self.threshold = float(bundle["threshold"])
        self.data_dir = Path(data_dir)
        self.feature_names = json.loads((self.data_dir / "feature_names.json").read_text())
        if self.feature_names != bundle["feature_names"]:
            raise ValueError("Input feature order does not match the saved model.")
        self.positive_column = list(self.model.classes_).index(1)
        self.matrices = {}

    def load_split(self, split):
        matrix = load_npz(self.data_dir / f"X_{split}.npz").tocsr()
        if matrix.shape[1] != len(self.feature_names):
            raise ValueError("Invalid feature count or row index.")
        self.matrices[split] = matrix

    def predict(self, split, row):
        if split not in self.matrices:
            self.load_split(split)
        matrix = self.matrices[split]
        if not 0 <= row < matrix.shape[0]:
            raise InvalidPreparedRow("Invalid feature count or row index.")
        x = matrix[row:row + 1]  # Keep the input two-dimensional.
        if not np.isfinite(x.data).all():
            raise ValueError("Input features must be finite.")
        p_slow = float(self.model.predict_proba(x)[0, self.positive_column])
        return {
            "split": split,
            "matrix_row": row,
            "p_slow": round(p_slow, 6),
            "threshold": round(self.threshold, 6),
            "predicted_slow": int(p_slow >= self.threshold),
        }



if __name__ == "__main__":
    main()
