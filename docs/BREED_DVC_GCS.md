# Breed Identification data versioning

Git contains lightweight DVC pointers for the Oxford dataset and selected
model. Their payloads use the shared course bucket's dedicated Breed prefix.
The small external evaluation sample and B0 baseline report are tracked in Git.

## Versioned assets

- `raw/breed_identification.dvc`: verified Oxford source archive.
- `raw/breed_identification_external/`: external Commons photos, frozen
  manifest, attribution, and excluded-photo records (Git-tracked).
- `results/breed_identification/preprocessing.dvc`: prepared images and the
  immutable train/validation/test split manifest.
- `results/breed_identification/experiments/product_v1.dvc`: selected B3
  checkpoint, class map, configuration, provenance, and evaluation artifacts.
- `docs/reports/breed_identification/baseline_b0_v1/`: B0 baseline
  configuration, metrics, and training evidence (Git-tracked; no weights).

## Remote

The shared `.dvc/config` retains the existing default and Austin remotes and
adds this Breed-specific remote:

```text
name: breed-gcs
url: gs://ac215-furcast/breed-identification
```

After authenticating to the shared course bucket, restore only Breed assets
with:

```bash
dvc pull -r breed-gcs raw/breed_identification.dvc \
  results/breed_identification/preprocessing.dvc \
  results/breed_identification/experiments/product_v1.dvc
```

Upload the Breed-tracked outputs with the same pointer paths and
`dvc push -r breed-gcs`. DVC transfers existing outputs; it does not run
preprocessing or train the model. Never commit service-account keys, OAuth
tokens, or `.dvc/config.local` credentials.
