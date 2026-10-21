# Breed Identification DVC and GCS

Breed data and model outputs are versioned with DVC. Git tracks the small
`.dvc` pointer files; the data payloads are stored in the team GCS bucket.

## Versioned assets

- `raw/breed_identification`: verified Oxford source archive.
- `results/breed_identification/preprocessed_v1`: 7,321 active extracted
  images.
- `results/breed_identification/splits_v1`: frozen train/validation/test
  manifests.
- `results/breed_identification/model_v1`: EfficientNet-B3 checkpoint, class
  map, configuration, provenance, training history, and evaluation summary.

The Git pointers are `raw/breed_identification.dvc` and the three DVC files in
`results/breed_identification/`.

## Breed-specific remote

The shared `.dvc/config` retains the team's existing default remote and the
Austin LOS remote. This contribution adds a separate Breed remote:

```text
gs://ac215-furcast/breed-identification
```

Use the explicit remote name so Breed commands do not read from or write to
another model's remote. After cloning, authenticate with an account that has
access to the team bucket, then run:

```bash
dvc pull -r breed-gcs raw/breed_identification.dvc \
  results/breed_identification/preprocessed_v1.dvc \
  results/breed_identification/splits_v1.dvc \
  results/breed_identification/model_v1.dvc
```

To check whether these assets need uploading:

```bash
dvc status -c -r breed-gcs raw/breed_identification.dvc \
  results/breed_identification/preprocessed_v1.dvc \
  results/breed_identification/splits_v1.dvc \
  results/breed_identification/model_v1.dvc
```

To upload existing local DVC cache objects, use `dvc push -r breed-gcs` with
the same four pointer paths. `dvc push` transfers existing outputs; it does
not run preprocessing or training. Never commit service-account JSON, OAuth
tokens, or other credentials. Keep local credential settings out of Git, for
example in `.dvc/config.local`.
