# FurCast — AC215 Group 17

FurCast is a shelter research prototype with four modules: breed identification,
slow-adoption risk, Austin shelter outcomes/length of stay, and photo engagement.
The modules use different targets and populations; their labels are not pooled.

## Run the four-module container pipeline

Requirements: Git, Docker with Compose, network access for image builds and DVC
restoration, and authorized Google Cloud credentials. Dataset and model payloads
are restored into Docker named volumes; no local dataset is required. Python,
uv and DVC run inside the images and do not need host installations.

From the repository root:

```bash
docker compose up
```

Equivalent entrypoints:

```bash
bash scripts/run_ms2.sh
# Or:
make run
```

This is a batch pipeline. Stages finish and exit; the default command does not
start a persistent web application. Successful execution requires the `complete`
service to exit zero and print `Pipeline passed`.

## Configure authentication once

Use an authorized Google account and an installed gcloud CLI:

```bash
gcloud auth application-default login
```

On a VM without a desktop, use `--no-launch-browser` and complete authorization
in the SSH terminal. Cloud Shell is a separate machine: authenticate inside the
VM where Docker will run. Find the credential directory with:

```bash
gcloud info --format='value(config.paths.global_config_dir)'
id -u
id -g
```

Create an ignored `.env` in the repository root, using your actual path and the
UID/GID owning the ADC file. For example, on Linux:

```dotenv
GCP_CREDENTIALS_DIR=/home/yourname/.config/gcloud
FURCAST_UID=1000
FURCAST_GID=1000
```

The directory must contain `application_default_credentials.json`. The restore
container mounts it read-only; retain its private file permissions. Do not commit
credentials or put tokens in Compose. An authorized VM service account can be used
instead of a personal ADC file; it needs object read/list access to all required
module locations in `gs://ac215-furcast`. Authentication does not itself grant
bucket access.

## Pipeline stages

The 13 services run according to successful-completion dependencies:

1. `bootstrap`: initialize named volumes and allocate a unique run directory.
2. `restore`: pull six DVC pointers covering seven outputs, then check DVC status.
3. `ingest`: record hashes of the actual inputs.
4. Run the four module chains, with preparation preceding model execution.
5. `complete`: verify inputs stayed unchanged and inventory generated outputs.

| Module | Preparation | Model execution |
|---|---|---|
| Adoption | Validate restored, frozen feature matrices | Train candidates, select a model and evaluate |
| Austin | Rebuild preprocessing from raw JSON | Run the maintained product training/evaluation workflow |
| Breed | Audit restored images and split manifests | Evaluate the restored trained checkpoint; no retraining |
| Pawpularity | Rebuild prepared photos from the raw ZIP and frozen references | Train the frozen-encoder baseline and run a sample prediction |

Restore failures prevent all downstream stages from starting. Model stages run
without network access and mount restored data read-only. Images use locked uv
environments. Image builds require network access and may download encoder weights.
The default pipeline does not rebuild Adoption's raw feature preprocessing or
retrain Breed.

## Data versions

Git stores code, dependency locks and DVC pointers. DVC restores these exact
reviewed snapshots using the explicit remote in each pointer:

- `raw/pawpularity.zip.dvc`
- `results/pawpularity/reference.dvc`
- `results/petfinder_adoption/preprocessing.dvc`
- `raw/austin_los/raw_austin.dvc`
- `results/breed_identification/preprocessing.dvc`
- `results/breed_identification/experiments/product_v1.dvc`

Module remotes use the `pawpularity`, `petfinder-adoption`, `austin-los` and
`breed-identification` locations under `gs://ac215-furcast`. The empty default
`dvc-store` location is not a substitute for them. Owners must publish the objects
referenced by their pointers. Do not create placeholder datasets or overwrite
another member's pointers. The runtime pipeline reads remote snapshots; it does
not push new outputs to DVC.

Each run records source hashes, DVC pointer contents, snapshot metadata hashes,
actual input hashes, stage exit codes, logs and final output hashes.

## Outputs, inspection and cleanup

The project has three named volumes: `data`, `cache` and `runs`. Each run writes
under `/runs/<UTC-timestamp>-<UUID>/`; `/runs/active.json` identifies the current
run. Inspect execution with:

```bash
docker compose ps -a
docker compose logs restore
docker compose logs complete
```

A successful run has all 13 services exited with code zero and a passing
`result.json`. Export artifacts after completion:

```bash
docker compose cp complete:/runs ./outputs
```

Exported run folders contain `request.json`, `dvc-restore.json`,
`input-versions.json`, per-stage logs/status files, module artifacts and
`result.json`. Keep generated results outside Git.

`docker compose up` attaches logs; its shell exit status alone does not certify
that every batch stage passed. Check the completion state and saved statuses.
Avoid `--exit-code-from` for this multi-stage batch graph: it can stop the pipeline
when an earlier one-shot service exits successfully.

Repeated runs allocate fresh output directories and reuse downloaded data/cache.
Run one invocation at a time per Compose project. `docker compose down` preserves
volumes. The following also deletes this project's cached data and saved runs:

```bash
docker compose down --volumes
```

## Verification

The clean-volume GCP acceptance passed all 13 services on October 21, 2026.
The measured bootstrap-to-completion time was approximately 24 minutes 36 seconds
on 4 vCPU / 16 GB RAM, with Docker build caches retained. A first image build
requires additional time. See the single [container pipeline validation document](docs/CONTAINER_PIPELINE_VALIDATION.md).
New acceptance scripts and detailed run artifacts are not part of this change.

### Running cloud instance

The screenshot below shows the GCP Compute Engine instance
`instance-20261020-000623` running in `us-central1-a`. It documents the running
environment for MS2. Pipeline execution logs and sample input/output are recorded
separately in the validation document linked above.

![Running GCP Compute Engine instance](docs/figures/gcp_instance_running.png)

## Other maintained entrypoints

The optional photo web demo remains separate:

```bash
docker compose -f compose.photo.yaml up --build -d
```

It uses the existing host-data contract and serves the page on port 8080;
see [MS2 delivery instructions](docs/ms2_delivery.md) for its inputs. It is not
the four-module batch pipeline above.

Module documentation:

- [Adoption runbook](docs/adoption_prediction_runbook_en.md)
- [Austin workflow](src/ml-workflow/austin_los/README.md)
- [Pawpularity handoff](docs/pawpularity_handoff.md)
- [MS2 status](docs/ms2_status_2026-10-21.md)

PetFinder.my is from Malaysia while Austin is a US shelter. Photo engagement is
not adoption probability. The eventual dashboard's risk-model selection remains
a team decision.
