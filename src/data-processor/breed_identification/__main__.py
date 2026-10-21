"""Compatibility entry point for the reviewed breed data audit."""

from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

runpy.run_module("breed_identification.audit_data", run_name="__main__")
