# Breed Identification DVC and GCS

Breed data and model payloads are versioned with DVC. Git contains their small
`.dvc` pointer files; the payloads live in the team GCS bucket.

## Versioned assets

- `raw/breed_identification` — verified Oxford archive.
- `results/breed_identification/preprocessed_v1` — 7,321 active images extracted
  from the archive.
- `results/breed_identification/splits_v1` — frozen train/validation/test split
  manifests.
- `results/breed_identification/model_v1` — EfficientNet-B3 checkpoint and its
  class map, config, provenance, training history, and evaluation summary.

The pointers are `raw/breed_identification.dvc` and the three `.dvc` files under
`results/breed_identification/`.

## Shared remote

The Breed-specific DVC remote is configured in `.dvc/config`:

```text
gs://ac215-furcast/breed-identification
```

The initial push completed (7,338 DVC objects); the earlier remote status check
reported the four assets in sync. A later status attempt could not open the local
DVC database, so rerun the remote check when that local cache issue is resolved.
This local database error does not itself indicate that the GCS objects are missing.

After cloning, authenticate with an account that has access to the team bucket and
run:

```bash
dvc pull raw/breed_identification.dvc \
  results/breed_identification/preprocessed_v1.dvc \
  results/breed_identification/splits_v1.dvc \
  results/breed_identification/model_v1.dvc
```

To check whether an asset needs to be uploaded, run `dvc status -c` with the same
four pointer paths. To upload missing cache objects, run `dvc push` with those
paths. `dvc push` transfers existing outputs; it does not run preprocessing or
training. The repository's current `dvc.yaml` has no Breed stage, so `dvc repro`
does not automatically rerun the Breed pipeline when its inputs change. The
containerized preprocessing command is documented in `docs/BREED_CONTAINERS.md`;
its host-mounted output can be added/versioned with DVC after the run.

Never commit service-account JSON, OAuth tokens, or other credentials. Keep local
credential settings out of Git (for example, in `.dvc/config.local`).
