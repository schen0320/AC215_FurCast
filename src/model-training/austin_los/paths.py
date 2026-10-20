"""Shared project paths and YAML configuration loading."""
from pathlib import Path

import yaml

from los_cox_data.paths import DATA_DIR, RESULTS_DIR, ROOT
FIGURES_DIR = RESULTS_DIR / 'product_v1' / 'figures'
CONFIG_DIR = Path(__file__).resolve().parent / 'configs'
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