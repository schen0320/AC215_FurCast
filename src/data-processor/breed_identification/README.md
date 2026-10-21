# Breed Identification data processing

This service owns the Oxford-IIIT Pet image audit and fixed split contract for
the FurCast breed classifier. The reviewed implementation remains in the
top-level `breed_identification` package so the current Docker image and API
continue to work while the team adopts the shared `src/` layout.

From the repository root:

```powershell
python src/data-processor/breed_identification/__main__.py \
  --manifest results/breed_identification/splits_v1/image_splits.csv \
  --image-root results/breed_identification/preprocessed_v1 \
  --output results/breed_identification/data_audit.json
```

Tracked inputs are restored with DVC. Do not commit raw or processed images to
Git.
