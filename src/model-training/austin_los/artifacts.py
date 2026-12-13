"""Load trusted pre-layout joblib artifacts without restoring old source files."""
import sys
from types import ModuleType

import joblib

from los_cox import models
from los_cox.models import b0_lookup, base, cox_cr, ridge_days
from los_cox_data import train_only_preprocessing


def load_artifact(path):
    """Temporarily map historical pickle module names to their namespaced owners."""
    legacy_src = ModuleType('src')
    legacy_src.__dict__.update(__path__=[], models=models)
    aliases = {
        'src': legacy_src,
        'train_only_preprocessing': train_only_preprocessing,
        'src.models': models,
        'src.models.base': base,
        'src.models.b0_lookup': b0_lookup,
        'src.models.cox_cr': cox_cr,
        'src.models.ridge_days': ridge_days,
    }
    previous = {name: sys.modules.get(name) for name in aliases}
    sys.modules.update(aliases)
    try:
        return joblib.load(path)
    finally:
        for name, module in previous.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
