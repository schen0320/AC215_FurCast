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
- `results/breed_identification/preprocessed_v1.dvc`: cleaned active images
- `results/breed_identification/splits_v1.dvc`: immutable split manifest
- `results/breed_identification/model_v1.dvc`: B3 checkpoint and evidence
