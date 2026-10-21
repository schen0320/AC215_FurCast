"""Compatibility entry point for the end-to-end breed workflow."""

from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

runpy.run_module("breed_identification.pipeline", run_name="__main__")
