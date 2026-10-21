# Breed Identification data versioning

The shared `.dvc/config` keeps the team's existing remotes and adds
`breed-gcs` at `gs://ac215-furcast/breed-identification`.

| Pointer | Contents |
|---|---|
| `raw/breed_identification.dvc` | Oxford source image archive |
| `results/breed_identification/preprocessing.dvc` | Prepared images and frozen train/validation/test split |
| `results/breed_identification/experiments/product_v1.dvc` | Selected EfficientNet-B3 checkpoint and evaluation artifacts |

After authenticating to the shared bucket, restore only Breed assets from the
repository root:

```powershell
dvc pull -r breed-gcs raw/breed_identification.dvc results/breed_identification/preprocessing.dvc results/breed_identification/experiments/product_v1.dvc
```

The small labeled external-photo sample is tracked directly in Git under
`raw/breed_identification_external/`; B0 baseline and evaluation reports are in
`docs/reports/breed_identification/`. No credentials belong in Git or in
`.dvc/config`.
