"""Oxford-IIIT Pet breed identification utilities."""
"""Shared import namespace for Breed modules split across team components."""

from .paths import PACKAGE_ROOT, REPOSITORY_ROOT

# Keep the public ``breed_identification.*`` imports stable while the actual
# implementations live in the component folders used by the team repository.
__path__ = [str(PACKAGE_ROOT)]
for _component in (
    "data-processor",
    "model-training",
    "model-deploy",
    "ml-workflow",
):
    _package_dir = REPOSITORY_ROOT / "src" / _component / "breed_identification"
    if _package_dir.is_dir():
        __path__.append(str(_package_dir))

__all__ = ["PACKAGE_ROOT", "REPOSITORY_ROOT"]
