"""Predict a prepared validation profile; never fits or reads target values."""
import argparse
import json
from pathlib import Path
import joblib
import numpy as np
from scipy.sparse import load_npz

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--row', type=int, default=0)
    args = parser.parse_args()
    bundle = joblib.load(args.model)
    names = json.loads((args.data_dir/'feature_names.json').read_text())
    if names != bundle['feature_names']:
        raise ValueError('Feature order differs from the fitted model')
    matrix = load_npz(args.data_dir/'X_validation.npz').tocsr()
    if matrix.shape[1] != len(names) or not 0 <= args.row < matrix.shape[0]:
        raise ValueError('Invalid shape or row')
    if not np.isfinite(matrix[args.row].data).all():
        raise ValueError('Non-finite input')
    model = bundle['model']
    p = float(model.predict_proba(matrix[args.row])[0, list(model.classes_).index(1)])
    threshold = float(bundle['threshold'])
    print(json.dumps({'matrix_row':args.row, 'p_slow':p, 'threshold':threshold,
                      'predicted_slow':int(p >= threshold),
                      'meaning':'Probability of AdoptionSpeed category 3 or 4; not LOS days.'}))

if __name__ == '__main__':
    main()
