# Breed Identification input/output contract

## Input

- One JPEG or PNG image, at most 8 MB and 20 million pixels.
- Training uses the DVC-tracked Oxford images and fixed split manifest.
- Images are resized/cropped to the model input size, normalized with ImageNet
  statistics, and augmented only in the training split.

## Output

`POST /predict-breed` returns JSON containing the Top 3 candidates and scores,
the leading-candidate margin, uncertainty/mixed-breed review fields, model
version, and SHA-256 checksum. The UI presents these values as suggestions for
staff review rather than verified ancestry.

## Versioned assets

- `raw/breed_identification.dvc`: original Oxford image archive
- `raw/breed_identification_external/`: Git-tracked external photo collection and labels
- `results/breed_identification/preprocessing.dvc`: prepared images and fixed split
- `results/breed_identification/experiments/product_v1.dvc`: B3 checkpoint and evidence
- `docs/reports/breed_identification/baseline_b0_v1/`: Git-tracked B0 baseline evidence
