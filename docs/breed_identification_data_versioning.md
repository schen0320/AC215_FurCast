# Breed Identification data versioning

The shared `.dvc/config` keeps the team's existing remotes and adds
`breed-gcs` at `gs://ac215-furcast/breed-identification`.

| Pointer | Contents |
|---|---|
| `raw/breed_identification/raw_oxford.dvc` | Oxford source image archive |
| `raw/breed_identification/external_photos.dvc` | Labeled external-photo evaluation sample and attribution |
| `results/breed_identification/preprocessing.dvc` | Prepared images and frozen train/validation/test split |
| `results/breed_identification/experiments/product_v1.dvc` | Selected EfficientNet-B3 checkpoint and evaluation artifacts |

After authenticating to the shared bucket, restore only Breed assets from the
repository root:

```powershell
dvc pull -r breed-gcs raw/breed_identification/raw_oxford.dvc raw/breed_identification/external_photos.dvc results/breed_identification/preprocessing.dvc results/breed_identification/experiments/product_v1.dvc
```

The external-photo sample is stored in the Breed GCS DVC remote; B0 baseline
and evaluation reports are in `docs/reports/breed_identification/`. No credentials belong in Git or in
`.dvc/config`.
