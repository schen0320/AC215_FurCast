"""Model registry for los_cox.scripts.train."""
from los_cox.models.cox_cs import CoxCS
from los_cox.models.km_baseline import KMBaseline
from los_cox.models.lgbm import LGBMLandmark

MODEL_REGISTRY = {
    'km_baseline': KMBaseline,
    'cox_cs': CoxCS,
    'lgbm': LGBMLandmark,
}
