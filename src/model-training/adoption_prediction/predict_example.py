"""Compatibility entry for the portable prepared-profile predictor."""
from pathlib import Path
import runpy
if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[2]/"model-deploy/adoption_prediction/predict.py"),run_name="__main__")
