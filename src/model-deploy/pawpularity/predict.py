"""Offline inference entry; uses the exact training module and environment."""
import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    target = Path(__file__).resolve().parents[2] / "model-training/pawpularity/pawpularity_baseline.py"
    sys.argv = [str(target), "predict", *sys.argv[1:]]
    runpy.run_path(str(target), run_name="__main__")
