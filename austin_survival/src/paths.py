"""Shared project paths and YAML configuration loading."""
import os
from pathlib import Path

import yaml

ROOT = Path(os.environ.get('FURCAST_ROOT', Path(__file__).resolve().parents[1])).resolve()
DATA_DIR = ROOT / 'raw'
RESULTS_DIR = ROOT / 'results'
FIGURES_DIR = RESULTS_DIR / 'product_v1' / 'figures'
CONFIG_DIR = ROOT / 'configs'
CURRENT_ARRAYS_DIR = RESULTS_DIR / 'austin_current_competing'


def load_config(config_path=None):
    """Load a project YAML config; relative config paths are rooted at the project."""
    path = Path(config_path) if config_path is not None else CONFIG_DIR / 'product_v1.yaml'
    if not path.is_absolute():
        path = ROOT / path
    with path.open(encoding='utf-8') as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise ValueError(f'Configuration must be a YAML mapping: {path}')
    return config