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

- `raw/breed_identification/raw_oxford.dvc`: original Oxford image archive
- `raw/breed_identification/external_photos.dvc`: external photo collection and labels
- `results/breed_identification/preprocessing.dvc`: prepared images and fixed split
- `results/breed_identification/experiments/product_v1.dvc`: B3 checkpoint and evidence
- `docs/reports/breed_identification/baseline_b0_v1/`: Git-tracked B0 baseline evidence

## Run locally

The component Dockerfile, `pyproject.toml`, and `uv.lock` are in
`src/model-training/breed_identification/`. From an authenticated checkout,
restore the B3 checkpoint and build/run the API from the repository root:

```powershell
dvc pull -r breed-gcs results/breed_identification/experiments/product_v1.dvc
docker build -f src/model-training/breed_identification/Dockerfile -t furcast-breed .
docker run --rm -p 127.0.0.1:8080:8080 furcast-breed
```

`POST /predict-breed` returns the Top-3 breeds (the old upload page at `/` was
removed on 2026-11-30). `GET /health` provides a health check. This is the Breed component; the team's one-command
orchestration is separate. The DVC remote `breed-gcs` points to
`gs://ac215-furcast/breed-identification` without storing credentials in Git.
See `docs/breed_identification_data_versioning.md` for the versioned asset map.
