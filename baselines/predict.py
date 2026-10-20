"""Inference without training, using a trusted reference model bundle."""
import argparse
import json
from pathlib import Path
import joblib
import numpy as np
from scipy.sparse import load_npz
from baselines.run import image_features


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--matrix', type=Path, help='NPZ after the original train-fitted preprocessor')
    g.add_argument('--image', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    bundle = joblib.load(a.model)
    if bundle['feature_version'] != 1:
        raise ValueError('Unknown feature contract')
    is_image = bundle['task'] in ('oxford', 'stanford')
    if is_image != bool(a.image):
        raise ValueError('Input modality does not match model')
    x = image_features(a.image.read_bytes())[None, :] if a.image else load_npz(a.matrix)
    if not np.isfinite(x if isinstance(x, np.ndarray) else x.data).all():
        raise ValueError('Non-finite input')
    prediction = bundle['model'].predict(x).tolist()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('x') as f:
        json.dump({'task': bundle['task'], 'prediction': prediction}, f, indent=2)
    print(f'Predicted {len(prediction)} rows -> {a.output}', flush=True)


if __name__ == '__main__':
    main()
