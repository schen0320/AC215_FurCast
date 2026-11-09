# FurCast — AC215 Group 17

FurCast is a shelter research prototype with four modules: breed identification,
slow-adoption risk, Austin shelter outcomes/length of stay, and photo engagement.
The modules use different targets and populations; their labels are not pooled.

## Milestone 2 rubric coverage

### 1. Virtual Environment Setup

Docker, Docker Compose, uv lockfiles, DVC restoration, GCP authentication, and
running-instance evidence are documented in
[Configure authentication once](#configure-authentication-once) and
[Running cloud instance](#running-cloud-instance).

### 2. End-to-End Containerized Pipeline

The one-command Compose pipeline, service graph, Dockerized responsibilities,
data/version tracking, run instructions, and real-data acceptance evidence are
documented in [Run the four-module container pipeline](#run-the-four-module-container-pipeline),
[Dockerized pipeline architecture](#dockerized-pipeline-architecture), and
[Verification](#verification).

### 4. ML workflows

An overview of the four modules' pipeline stages is provided in
[Pipeline stages](#pipeline-stages). Austin's modeling rationale and lessons
learned are discussed in [what we learned](#what-we-learned), and project
limitations and next steps are covered in
[Limitations and next steps](#limitations-and-next-steps).

### 5. Application Mock-up

The mock-ups, working frontend/backend skeleton, basic interaction, and
browser evidence are documented in
[Application mock-up and working app skeleton](#application-mock-up-and-working-app-skeleton).

## Evidence summary

| Requirement | Primary evidence |
|---|---|
| Containerized components and one-command pipeline | [compose.yaml](compose.yaml), Dockerfiles, and `docker compose up` |
| End-to-end execution | [Container pipeline validation](docs/CONTAINER_PIPELINE_VALIDATION.md) |
| Data and version tracking | DVC pointers, explicit remotes, run manifests, and recorded input/output hashes |
| Vision model workflows | [Pipeline stages](#pipeline-stages), module reports, and validation artifacts |
| Austin modeling rationale | [Austin model report](<docs/austin_los_P(adopt)_report.md>) and [Austin deployment README](src/model-deploy/austin_los/README.md) |
| Austin MS3 legacy schema data | [PR #11 handoff: DVC pull, B-layer reader, field mapping and scope](docs/austin_ms3_preprocessing.md) — legacy remains independent and unassigned; no model training |
| Application interaction | [Frontend](src/frontend-app/index.html), [API](src/api-service/server.py), browser screenshot, and HTTP 200 log |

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
start a persistent web application. A successful run requires all 13 services
to exit zero; `complete` must exit zero, print `Pipeline passed`, and write a
`result.json` with `status: passed`.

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

| Module      | Preparation                                                    | Model execution                                               |
| ----------- | -------------------------------------------------------------- | ------------------------------------------------------------- |
| Adoption    | Validate restored, frozen feature matrices                     | Train candidates, select a model and evaluate                 |
| Austin      | Rebuild preprocessing from raw JSON                            | Run the maintained product training/evaluation workflow       |
| Breed       | Audit restored images and split manifests                      | Evaluate the restored trained checkpoint; no retraining       |
| Pawpularity | Rebuild prepared photos from the raw ZIP and frozen references | Train the frozen-encoder baseline and run a sample prediction |

Restore failures prevent all downstream stages from starting. Model stages run
without network access and mount restored data read-only. Images use locked uv
environments. Image builds require network access and may download encoder weights.
The default pipeline does not rebuild Adoption's raw feature preprocessing or
retrain Breed.

### Container and uv files

| Component | Container and environment files |
|---|---|
| DVC restore | `containers/dvc/restore.Dockerfile`, `containers/dvc/pyproject.toml`, `containers/dvc/uv.lock` |
| Austin end-to-end evaluation | `containers/e2e/austin.Dockerfile`, `src/ml-workflow/austin_los/pyproject.toml` |
| Breed evaluation | `containers/e2e/breed.Dockerfile`, `containers/e2e/breed-env/pyproject.toml`, `containers/e2e/breed-env/uv.lock` |
| Adoption training | `src/model-training/adoption_prediction/Dockerfile`, `src/model-training/adoption_prediction/pyproject.toml`, `src/model-training/adoption_prediction/uv.lock` |
| Pawpularity preprocessing | `src/data-processor/pawpularity/Dockerfile`, `src/data-processor/pawpularity/pyproject.toml`, `src/data-processor/pawpularity/uv.lock` |
| Pawpularity training | `src/model-training/pawpularity/Dockerfile`, `src/model-training/pawpularity/pyproject.toml`, `src/model-training/pawpularity/uv.lock` |
| Photo application API | `src/api-service/Dockerfile`, `src/api-service/pyproject.toml`, `src/api-service/uv.lock` |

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

## Dockerized pipeline architecture

The one-shot services and their responsibilities are listed under
[Pipeline stages](#pipeline-stages). Each uses a pinned Docker/uv environment
and communicates through the `data`, `cache`, and `runs` volumes. Model stages
run offline after restore and mount restored inputs read-only. The pipeline
reuses Adoption feature matrices and the released Breed checkpoint rather than
rebuilding every upstream dataset or retraining every model; see
[Outputs, inspection and cleanup](#outputs-inspection-and-cleanup) for run
artifacts and [Verification](#verification) for acceptance results.

## Outputs, inspection and cleanup

The project has three named volumes: `data`, `cache` and `runs`. Each run writes
under `/runs/<UTC-timestamp>-<UUID>/`; `/runs/active.json` identifies the current
run. Inspect execution with:

```bash
docker compose ps -a
docker compose logs restore
docker compose logs complete
```

The run's `result.json` records whether completion passed. Export artifacts
after completion:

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
New development test scripts, full batch-run logs, metrics exports, and
per-run batch artifacts are archived outside this checkout; the validation
document contains selected excerpts. Separate photo API/browser evidence is
included below.

### Running cloud instance

The screenshot below shows the GCP Compute Engine instance
`instance-20261020-000623` running in `us-central1-a`. It documents the running
environment for MS2. Pipeline execution logs and sample input/output are recorded
separately in the validation document linked above.

![Running GCP Compute Engine instance](docs/figures/gcp_instance_running.png)

## Application mock-up and working app skeleton

The Milestone 1 concept is refined into a small photo-assessment prototype:
the user selects a JPEG or PNG, sees a local preview, submits it to the
backend, and receives a Pawpularity engagement score. The UI explicitly
separates photo engagement from adoption risk and Austin length-of-stay
predictions. The frontend is [src/frontend-app/index.html](src/frontend-app/index.html)
and the backend exposes `/health`, `/api/metrics`, and `POST /api/assess` from
[src/api-service/server.py](src/api-service/server.py).

Run the photo application separately from the default four-module batch pipeline.
Restore its host inputs and select a fresh output directory using the
[photo demonstration instructions](docs/ms2_delivery.md#separate-photo-web-demonstration),
then launch:

```bash
docker compose -f compose.photo.yaml up --build -d
```

After `photo-app` is healthy, open `http://127.0.0.1:8080`, choose a photo,
and click **Assess photo**.
The UI displays the selected image and the backend response as a score out of 100. The API validates the image type, size, dimensions, and model readiness;
it does not treat the score as an adoption prediction.

The following PR #10 evidence is included as a sanitized interaction record:
the real browser upload returned HTTP 200 and displayed `41.2/100`, matching
the CLI result `41.17948804694` after rounding. The evidence was collected with
an isolated validation runtime and is retained as supporting evidence.
PR #10's photo API timeout fix is integrated; the existing same-filesystem ZIP
fix is retained. The merged implementation is also checked against a fresh
four-module VM run, as recorded in the container pipeline validation document.

![Pawpularity browser upload success](docs/evidence/ms2/pawpularity-20261022/web-success.jpg)

- [Application/API evidence report](docs/evidence/ms2/pawpularity-20261022/README.md)
- [Browser interaction log](docs/evidence/ms2/pawpularity-20261022/logs/api-success.log)
- [CLI prediction log](docs/evidence/ms2/pawpularity-20261022/logs/prediction-success.log)
- [Application mock-up image 1](src/frontend-app/2e77cabd9d41d91f51de16fb979a90e5.png)
- [Application mock-up image 2](src/frontend-app/42c19bb62c511071dd493fca1503e197.png)

## Other maintained entrypoints

The optional photo web demo is separate from the batch pipeline. See the
[application instructions](#application-mock-up-and-working-app-skeleton) for
its startup command and [MS2 delivery instructions](docs/ms2_delivery.md) for
the host-data inputs.

Module documentation:

- [Adoption runbook](docs/adoption_prediction_runbook_en.md)
- [Austin workflow](src/ml-workflow/austin_los/README.md)
- [Pawpularity handoff](docs/pawpularity_handoff.md)
- [MS2 status](docs/ms2_status_2026-10-21.md)

## what we learned

1. Austin length-of-stay

- Not every animal gets adopted. About 40% leave by other routes (transfer, return to owner, etc.). Predicting “days to adoption” for every animal assumes they will all be adopted, so we moved to a competing-risks setup that models adoption and other exits separately.
- Dropping unfinished stays biased the data. Our first version excluded animals without an outcome yet, which skewed the data toward short stays. We now keep them as censored observations.
- Low MAE can be misleading. A regression trained only on adopted animals had the lowest error but consistently predicted stays that were too short. That is the harmful direction for spotting slow-track animals.
- Most of the gain comes from easy cases. Most of the improvement came from flagging animals with unknown sex, which almost always leave by other routes. For typical animals the ranking is only moderate, so we dropped the priority tiers and expose just two outputs: the 30-day adoption probability and the median remaining stay.
- Follow-up is short and outcomes drift over time, so predictions stop at day 60 and require ongoing monitoring.

The implementation and input/output definitions are documented in the
[Austin model report](<docs/austin_los_P(adopt)_report.md>) and the
[Austin deployment README](src/model-deploy/austin_los/README.md).

2. Containerization

We learned that Docker alone doesn't guarantee reproducibility. We also need consistent inputs, dependencies, and data versions. Testing with clean Docker volumes helped us discover problems that were hidden on our local machines. We also realized that successfully building a Docker image doesn't mean the entire pipeline will run successfully. Finally, we learned that batch training and real-time inference are different, and each of our models predicts a different outcome.

## Limitations and next steps

- Adoption reuses the reviewed feature matrices, and Breed evaluates the released checkpoint rather than retraining during the default pipeline.
- The Pawpularity sample prediction demonstrates execution with a training image and it is not a held-out test score.
- PetFinder.my is from Malaysia, while Austin is a US shelter, so results may
  not generalize across populations. The team still needs to choose which
  adoption-risk model drives the dashboard; photo engagement is not adoption
  probability.
- The application is a research prototype. Its scores support inspection and experimentation, not automated shelter decisions or guarantees of adoption.
- Next steps are to repeat validation on fresh snapshots, monitor temporal
  drift, and evaluate held-out outcomes where available before using model
  outputs in a production workflow.
