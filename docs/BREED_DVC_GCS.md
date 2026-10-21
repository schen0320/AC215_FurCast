# Breed Identification DVC and GCS

The four versioned payload directories listed below are managed by DVC, while
Git stores their pointer files. The current Docker snapshot also keeps a
deployment copy of the B3 checkpoint so the Milestone 2 demo remains runnable
before the shared GCS remote is approved. After the first verified `dvc push`
and clean-clone `dvc pull`, that deployment copy can be materialized from DVC.

## Local setup

Install DVC with Google Cloud Storage support:

```bash
python -m pip install "dvc[gs]==3.66.1"
```

The four tracked assets are:

- `raw/breed_identification`
- `results/breed_identification/preprocessed_v1`
- `results/breed_identification/splits_v1`
- `results/breed_identification/model_v1`

## GCS remote

The committed remote must use an existing team-approved bucket and a
model-specific prefix:

```bash
dvc remote add -d breed-gcs gs://BUCKET_NAME/breed-identification
gcloud auth application-default login
dvc push
```

Never commit service-account JSON or other credentials. If a service account is
used, store its path only in `.dvc/config.local`:

```bash
dvc remote modify --local breed-gcs credentialpath /path/to/key.json
```

After a fresh clone, run `dvc pull` to restore the four assets.
