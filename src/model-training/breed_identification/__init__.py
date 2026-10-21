"""Shared import namespace for the Breed components."""

from .paths import (
    EXTERNAL_PHOTOS_ROOT,
    OXFORD_IMAGES_ROOT,
    OXFORD_SPLIT_ROOT,
    PACKAGE_ROOT,
    PRODUCT_MODEL_ROOT,
    REPOSITORY_ROOT,
    RESULTS_ROOT,
)

__path__ = [str(PACKAGE_ROOT)]
for _component in ("data-processor", "model-deploy", "ml-workflow"):
    _component_path = REPOSITORY_ROOT / "src" / _component / "breed_identification"
    if _component_path.is_dir():
        __path__.append(str(_component_path))

__all__ = [
    "EXTERNAL_PHOTOS_ROOT", "OXFORD_IMAGES_ROOT", "OXFORD_SPLIT_ROOT",
    "PACKAGE_ROOT", "PRODUCT_MODEL_ROOT", "REPOSITORY_ROOT", "RESULTS_ROOT",
]
