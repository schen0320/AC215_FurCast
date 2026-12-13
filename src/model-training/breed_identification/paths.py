"""Repository paths shared by the Breed components."""

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = PACKAGE_ROOT.parents[2]
RAW_ROOT = REPOSITORY_ROOT / "raw"
RESULTS_ROOT = REPOSITORY_ROOT / "results" / "breed_identification"
OXFORD_SPLIT_ROOT = RESULTS_ROOT / "preprocessing" / "splits_v1"
OXFORD_IMAGES_ROOT = RESULTS_ROOT / "preprocessing" / "images_v1"
EXTERNAL_PHOTOS_ROOT = RAW_ROOT / "breed_identification" / "external_photos"
PRODUCT_MODEL_ROOT = RESULTS_ROOT / "experiments" / "product_v1"
