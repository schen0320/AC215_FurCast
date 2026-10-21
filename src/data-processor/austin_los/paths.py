"""Shared local data roots for the LOS components."""
import os
from pathlib import Path

ROOT = Path(os.environ.get('FURCAST_ROOT', Path(__file__).resolve().parents[3])).resolve()
DATA_DIR = ROOT / 'raw' / 'austin_los' / 'raw_austin'
RESULTS_DIR = ROOT / 'results' / 'austin_los'


def raw_data_dir():
    return DATA_DIR


def results_dir():
    return RESULTS_DIR
