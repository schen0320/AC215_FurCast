"""Compatibility entry point for EfficientNet-B3 training."""

from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

runpy.run_module("breed_identification.train", run_name="__main__")
