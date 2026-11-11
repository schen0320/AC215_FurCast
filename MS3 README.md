# FurCast — Milestone 3

> **Change highlighting:** Additions or modifications relative to Milestone 2 are marked **[MS3 change]** throughout this README.

### Summary of MS3 changes

| Area | **[MS3 change]** | Section |
|---|---|---|
| Training | Austin LOS training packaged as one container (`los-cox-train`) and run as a serverless **Vertex AI CustomJob** | [Part 1](#part-1--reproduce-training-runs) |
| Experiment tracking | **Weights & Biases** tracking for every run (config, data/split hashes, Git SHA, Vertex job ID, metrics, model artifact) | [1.2](#12-experiment-tracking-with-weights--biases) |
| Models | New **LightGBM landmark model** (`lgbm`) alongside the KM baseline and cause-specific Cox model from MS2 | [1.1](#11-models) |
| Preprocessing | Legacy/current schema alignment and a combined training package; frozen current evaluation labels preserved | [1.4.1](#141-preprocessing-changes-from-milestone-2-to-milestone-3) |
| Data | Processed data published as immutable, versioned GCS snapshots with a `manifest.json`; frozen validation/test split IDs | [1.4](#14-data-snapshots-and-splits) |
| API | Austin adoption probability and remaining-stay endpoints; Adoption Speed, Pawpularity, and Breed APIs | [Part 4](#part-4--access-the-api) |
| Deployment / Pipeline | Deployment details pending; Austin v2 pipeline documented below | Parts 2–3 |

**[MS3 change]** Austin is now live on Cloud Run. [Part 2](#part-2--deploy-the-service) records the deployment and its public HTTPS checks.

---

## Part 1 — Reproduce training runs

### 1.1 Models

Milestone 2 ran Austin training/evaluation as part of the multi-module local pipeline. Milestone 3 adds a standalone, reproducible Austin competing-risks training workflow on Vertex AI with W&B tracking. Registered models:

| Model key | Purpose | Config | MS3? |
|---|---|---|---|
| `km_baseline` | Train-derived Aalen–Johansen reference curves (population average; reference for BSS) | [`km_baseline.yaml`](src/model-training/austin_los/configs/km_baseline.yaml) | ported |
| `cox_cs` | Cause-specific Cox model for adoption and other exits (expected LOS + adoption probability) | [`cox_cs.yaml`](src/model-training/austin_los/configs/cox_cs.yaml) | ported |
| `lgbm` | Landmark model: P(adoption in the next 30 days \| still in care at day *d*) | [`lgbm.yaml`](src/model-training/austin_los/configs/lgbm.yaml) | **[MS3 change] new** |

**[MS3 change] LightGBM landmark model.** Training stacks eligible observations at landmarks *d* = 0, 14, 30, 60 using the dataset-specific preprocessed features (86 for `current_competing/v1`; 90 for `combined_competing/v1`) plus landmark day and age at landmark. Label = adoption within (*d*, *d*+30]; a competing exit or remaining in care is a non-adoption; window-censored observations without an event are excluded. Early stopping (100 rounds) uses validation. `lgbm` predicts adoption probability only; `cox_cs` remains the source of expected length-of-stay. Because LightGBM produces no survival curves, compare it on the shared landmark metrics (`d0/…`, `d30/…`).

All models use seed 42. `cox_cs` selects alpha on validation and `lgbm` early-stops on validation (W&B tags `alpha_on_val`, `hparams_on_val`); **test data is never used for model selection.**

### 1.2 Experiment tracking with Weights & Biases

**[MS3 change]**

- **Project:** <https://wandb.ai/furcast215/furcast215> (entity `furcast215`, project `furcast215`). Teaching staff: _<invited to the team / public project / report link>_.
- **What each run records:** code version (`git_sha`), exact data (`data_manifest` with DVC md5 and file hashes,
  frozen `split_ids_md5`), run settings (`model`, `seed`, hyperparameters, `vertex_job_id`),
  validation metrics (`val/…`, landmark `d0/…`, `d30/…`), diagnostic plots, and the trained model directory
  as a W&B model artifact. Together, image tag + data snapshot + config + seed reproduce a run exactly.

- **Authentication:** inside Vertex AI, the job reads the W&B API key from **Secret Manager** (`wandb-api-key`) using its service account; the key is never in the image, job spec or repository. Locally, run `wandb login` (or export `WANDB_API_KEY`).
- **Comparing models:** in the W&B runs table filter on tag `vertex`, group by `config.model`, and chart `d0/brier_adopt_30d`, `d0/bss_adopt_30d`, `d0/auc_adopt_30d`.

### 1.3 Serverless training on Vertex AI [MS3 change]

```text
local code + locked dependencies
  -> build/push image to Artifact Registry          (no training happens here)
  -> submit CustomJob to Vertex AI
  -> Vertex AI runs `los-cox-train` on data read from GCS
  -> config / metrics / model artifact logged to W&B; model files written to GCS
```

#### Prerequisites

Tools: `gcloud`, Docker with `buildx`, `uv`. Shared, non-secret settings are committed in [`config/gcp.env`](config/gcp.env) (`PROJECT_ID`, `REGION`, `DATA_BUCKET`, `AR_REPO`, `SERVICE_ACCOUNT`, `WANDB_ENTITY`, `WANDB_PROJECT`, `WANDB_SECRET_NAME`). Run from the repository root:

```bash
set -a; source config/gcp.env; set +a
gcloud auth login
gcloud auth application-default login
gcloud auth configure-docker us-central1-docker.pkg.dev
uv sync --project src/model-training/austin_los
```

#### One-time GCP setup (already done for project `ac215-508611`)

- APIs enabled: Agent Platform (`aiplatform`), Artifact Registry, Cloud Run, Cloud Build, Secret Manager
- Artifact Registry Docker repo `furcast215` in `us-central1`
- Service account `furcast-ml@ac215-508611.iam.gserviceaccount.com` with roles: Agent Platform (Vertex AI) User, Storage Object Admin, Artifact Registry Reader, Secret Manager Secret Accessor, Logs Writer
- Secret `wandb-api-key` in Secret Manager

#### Step 1 — Build and push the training image

The tag is the current Git short SHA, so commit first (the script warns on uncommitted changes). The image contains code and locked runtime dependencies only — no data, model or secrets.

```bash
IMG=$(bash src/model-training/austin_los/scripts/build_push.sh)
echo "$IMG"   # us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-los-train:<sha>
```

#### Step 2 — Submit Vertex AI CustomJobs

```bash
cd src/model-training/austin_los
DATA_URI=gs://ac215-furcast/processed/austin_los/current_competing/v1

uv run python scripts/submit_vertex_job.py --image "$IMG" --model km_baseline \
  --config configs/km_baseline.yaml --data-uri "$DATA_URI" --run-name km-v1-vertex

uv run python scripts/submit_vertex_job.py --image "$IMG" --model cox_cs \
  --config configs/cox_cs.yaml --data-uri "$DATA_URI" --run-name cox_cs-v1-vertex

uv run python scripts/submit_vertex_job.py --image "$IMG" --model lgbm \
  --config configs/lgbm.yaml --data-uri "$DATA_URI" --run-name lgbm-v1-vertex
```

**Job configuration** (defaults in `scripts/submit_vertex_job.py`):

| Setting | Value |
|---|---|
| Job type | Vertex AI CustomJob, 1 replica, custom container |
| Region | `us-central1` |
| Machine | `n1-standard-4` (override with `--machine-type`) |
| Service account | `$SERVICE_ACCOUNT` |
| Staging | `$DATA_BUCKET/vertex-staging` (override with `--staging-bucket`) |
| Container entrypoint | `los-cox-train --model … --config … --data-uri … --output-uri … --run-name …` |
| Env passed to container | `PROJECT_ID`, `WANDB_ENTITY`, `WANDB_PROJECT`, `WANDB_SECRET_NAME` (no secrets) |
| Outputs | `$DATA_BUCKET/models/austin_los/<model>/<wandb_run_id>/{model.joblib, schema.json, metrics.json, config.yaml}` |

The submitter returns after submission and prints the job resource name and console URL. Monitor from the CLI:

```bash
gcloud ai custom-jobs describe <JOB_ID> --region=$REGION --format="value(state)"
gcloud ai custom-jobs stream-logs <JOB_ID> --region=$REGION
```

#### Reproducing a run exactly

Keep the same **image tag (Git SHA)**, **data snapshot** (`--data-uri`), **config** and **seed**; all four are recorded in the W&B run, so any reference run below can be re-submitted from its W&B config. Use unique `--run-name`s for repeated experiments.

#### Local run (optional, development only)

```bash
cd src/model-training/austin_los
uv run los-cox-train --model cox_cs --config configs/cox_cs.yaml \
  --data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1 \
  --output-uri /tmp/austin_out --no-wandb
```

### 1.4 Data snapshots and splits

**[MS3 change]** Processed data is versioned with DVC and published as **immutable GCS snapshots** with `scripts/publish_processed.sh <version>`; publishing refuses to overwrite an existing version. Each snapshot has a `manifest.json` (data version, Git SHA, DVC md5, per-file md5, split-ID hashes). Training reads only these snapshots via `--data-uri`.

Splits are temporal and fixed in `furcast_data.py` (`CURRENT_CUTOFFS`): train intakes before 2026-01-01, validation 2026-01-01 to 2026-07-01, test after 2026-07-01 through the snapshot date; each split has its own outcome cutoff. Animals whose episodes cross a boundary are excluded (460 episodes). Validation/test episode IDs are frozen in [`splits/`](src/model-training/austin_los/splits/) and verified at load time. **Test data is not loaded in the default job** and is reserved for a final, pre-specified evaluation. See the [Austin LOS training README](src/model-training/austin_los/README.md) for details.


### 1.4.1 Preprocessing changes from Milestone 2 to Milestone 3

**[MS3 change] Austin current + legacy training data.** MS2 already versioned both current and legacy raw JSON snapshots and supported historical experiments. Its frozen `current_competing` package used current-system episodes for training and evaluation. MS3 adds a separately versioned `combined_competing/v1` package: legacy records are cleaned and aligned to the current intake-feature schema, then added **only to training**. The source data remains the frozen MS2 snapshot; this release does not replace it with a fresh upstream download.

| Preprocessing area | Milestone 2: frozen current package | Milestone 3: combined package |
|---|---|---|
| Training population | 7,398 current episodes; legacy data was not part of this current training package | 7,398 current + 159,512 legacy = **166,910 training episodes** |
| Schema and cleaning | Current-system intake features, outcome labels, split assignments and train-fitted preprocessing | Explicit legacy-to-current field/category mappings; ambiguous composite breed/color values remain `Unknown`; source records and exclusion reasons are retained for audit |
| Legacy episode construction | Historical data existed separately from the frozen current package | Match the nearest outcome for the same legacy animal strictly after intake and before its next intake; isolate unknown outcomes, conflicting records and unreliable timelines |
| Labels and censoring | Existing competing-risks labels: adoption, other exit and censoring | Preserve current labels; legacy contributes 81,445 adoptions, 76,823 other exits and 1,244 assumed administrative censors at **2025-05-05 end-of-day, America/Chicago** |
| Evaluation splits | Frozen validation: **5,755**; test: **3,440** | Preserve current validation/test membership, physical order and label CSV bytes; no legacy episodes enter validation/test and no date-only migration exclusion is applied |
| Feature fitting | Fit preprocessing on current train only; **86 encoded columns** | Fit preprocessing on combined train only; **90 encoded columns**, including four additional Unknown/Other columns. Validation/test are transformed with the new preprocessor |
| Versioning and handoff | DVC-versioned raw inputs, matrices, labels and fitted preprocessor | Separate core and provenance DVC targets; immutable GCS release with manifest/checksums; actual-loader checks on local, DVC-restored and GCS-downloaded bundles |

The 86-to-90 change is an expansion of the **encoded feature space**, not four new raw input fields. Column order also changes, so the combined matrices, `feature_names.json`, fitted preprocessor and newly trained model must be used together. Frozen evaluation **labels** remain byte-identical; evaluation **feature matrices** are regenerated in the new 90-column space.

**Published data and reproduction.** The combined package is available at:

```text
gs://ac215-furcast/processed/austin_los/combined_competing/v1/
```

Its DVC targets are `results/austin_los/combined_competing/v1.dvc` (11 core files) and `results/austin_los/combined_competing/v1_provenance.dvc` (8 provenance files), available in [PR #11](https://github.com/schen0320/AC215_FurCast/pull/11). The GCS release contains 22 objects including the frozen split-ID lists and root manifest. Publication was followed by DVC recovery from an initially empty cache, an independent full GCS download, checksum comparisons and real training-loader verification. See the [release handoff and exact commands](https://github.com/schen0320/AC215_FurCast/blob/b563a009cb4c4799617b21bbf3f325796e7875da/docs/austin_combined_competing_v1.md) and [execution evidence](https://github.com/schen0320/AC215_FurCast/tree/b563a009cb4c4799617b21bbf3f325796e7875da/docs/austin_ms3_evidence/formal-release-20261110).

**Scope and limitations.** Legacy/current animal IDs do not provide a verified cross-system identity mapping. Source prefixes prevent identifier collisions but do not establish independence of physical animals across systems. Unmatched legacy episodes are censored under the agreed administrative assumption, not confirmed in-care status; 37 retained censor intervals cross a later intake and are flagged. These limitations remain documented.

The preprocessing release did **not** train or evaluate new models. The existing commands and reference metrics that specify `current_competing/v1` remain current-only results. To run a separate combined-data experiment, use the combined URI with a new model output directory; do not reuse the old 86-column model.

### 1.5 Reference runs (evidence)

All runs below were trained on Vertex AI and tracked in W&B (validation metrics, `current_competing/v1`).

| Model | W&B run | Vertex job ID | Image tag | `d0/brier_adopt_30d` ↓ | `d0/bss_adopt_30d` ↑ | `d0/auc_adopt_30d` ↑ |
|---|---|---|---|---|---|---|
| `km_baseline` | [km-v1-vertex](<URL>) | `<id>` | `<sha>` | 0.216 | 0 | 0.500 |
| `cox_cs` | [cox_cs-v1-vertex](<URL>) | `<id>` | `<sha>` | 0.194 | 0.100 | 0.695 |
| `lgbm` | [lgbm-v1-vertex](<URL>) | `<id>` | `<sha>` | 0.164 | 0.243 | 0.809 |

Validation metrics are optimistic for `cox_cs` and `lgbm` because hyperparameters were selected on validation.

![W&B run tracked from a Vertex AI job](docs/images/wandb_run_cox_vertex.png)
![Vertex AI custom job succeeded](docs/images/vertex_job_succeeded.png)
![Model comparison in W&B](docs/images/wandb_model_comparison.png)

### 1.6 Multi-GPU / distributed training

**Not applicable for the current-only reference runs.** All three models are CPU models on tabular data (`current_competing/v1`: ~7.4k training episodes, 86 features), and each trains in about a minute or less on a single `n1-standard-4`. Multi-GPU or distributed training would add cost and complexity without speeding them up. `--machine-type` is exposed if a larger machine is ever needed.

---

## Part 2 — Deploy the service

**[MS3 change]** We deployed the Austin prediction API as a Cloud Run service. The deployed API uses the Austin M1 model to estimate 30-day adoption probability and remaining shelter stay.

### 2.1 Cloud Run configuration

| Setting | Value |
|---|---|
| Project / region | `ac215-508611` / `us-central1` |
| Service / verified revision | `furcast-austin-los` / `furcast-austin-los-00002-xax` |
| HTTPS URL | <https://furcast-austin-los-kfdpaun62a-uc.a.run.app> |
| Access | Public invocation. Teaching staff can call the API without a Google Cloud account. |
| Runtime service account | `furcast-ml@ac215-508611.iam.gserviceaccount.com` |
| Runtime limits | 1 vCPU, 1 GiB memory, concurrency 1, 60-second timeout |
| Scaling / billing | 0–2 instances, request-based billing |
| Startup probe | `GET /health` on port `8080` after the model loads and a sample prediction succeeds |

The container reads the model and its fitted preprocessor from `gs://ac215-furcast/austin-los` using the runtime service account. The DVC pointers identify the artifacts and the loader checks the downloaded file hashes. The tested `linux/amd64` image was pushed to Artifact Registry and deployed by digest.

### 2.2 Call the public API

The Austin routes in Part 4 also work at the Cloud Run URL. This sample represents a dog that has been in the shelter for 14 days. `POST /predict` returns both results. `/predict/adoption` returns the adoption probability, and `/predict/remaining-stay` returns the median remaining days until any exit or a lower bound when the median falls outside the prediction window.

```bash
url=https://furcast-austin-los-kfdpaun62a-uc.a.run.app
sample='{"episode_id":"furcast-cloud-run-smoke","species":"Dog","intake_type":"Stray","intake_condition":null,"sex_at_intake":"Male","breed_at_intake":"American Pit Bull Terrier","color_at_intake":"White","age_days_approx":730,"intake_month":3,"days_in_shelter":14}'

curl -fsS "$url/health"
for route in predict predict/adoption predict/remaining-stay; do
  curl -fsS "$url/$route" -H 'Content-Type: application/json' --data-binary "$sample"
  printf '\n'
done
```

### 2.3 Redeploy the verified image

Use Cloud Shell with `gcloud` and `jq`. The deployer needs permission to update the service, read the registry image and use the runtime service account. From the repository root, prepare a checkout containing the deployment scripts:

```bash
git fetch origin milestone3-runcloud
git worktree add --detach ../furcast-cloud-run 21aac10172e6b6d69ab47af08f6b06d8b59a460a
cd ../furcast-cloud-run
source config/gcp.env
```

Deploy the verified digest to a tagged revision, run the public checks, then move traffic to that revision:

```bash
service=furcast-austin-los
tag="ms3-$(date -u +%Y%m%d%H%M%S)"
image="$AR_REPO/$service@sha256:fe7fdb1354af5b5086e0532c6694ec844234a53a15d283a81e1a7bbe2b1402df"
FURCAST_IMAGE="$image" FURCAST_DEPLOY_TAG="$tag" FURCAST_SOURCE_REVISION=59f8a98 \
  bash src/deploy/cloud-run/austin/deploy.sh --update

state=$(gcloud run services describe "$service" --project "$PROJECT_ID" --region "$REGION" --format=json)
revision=$(jq -er --arg tag "$tag" '.status.traffic[] | select(.tag == $tag) | .revisionName' <<< "$state")
tag_url=$(jq -er --arg tag "$tag" '.status.traffic[] | select(.tag == $tag) | .url' <<< "$state")
FURCAST_ACCESS=public FURCAST_URL="$tag_url" bash src/deploy/cloud-run/austin/smoke.sh &&
  gcloud run services update-traffic "$service" --project "$PROJECT_ID" --region "$REGION" \
    --remove-tags "$tag" --to-revisions "$revision=100" &&
  FURCAST_ACCESS=public bash src/deploy/cloud-run/austin/smoke.sh
```

See the [deployment guide](https://github.com/schen0320/AC215_FurCast/blob/21aac10172e6b6d69ab47af08f6b06d8b59a460a/src/deploy/cloud-run/austin/README.md) for building and testing a new image and rolling back traffic.

### 2.4 Verification and Cloud Logging

All 15 Austin tests passed in the release container. The public HTTPS checks returned `200` for readiness and all three prediction routes, and `422` for an empty prediction request. The sample returned `p_adopt_next30=0.23708243262201018` and a median remaining stay of 47 days. The split endpoints agreed with the combined response.

Cloud Logging records startup readiness, request path, status and latency. Project members with log access can open **Cloud Run → furcast-austin-los → Logs** or run:

```bash
gcloud run services logs read furcast-austin-los \
  --project ac215-508611 --region us-central1 --limit 30
```

The [release record](https://github.com/schen0320/AC215_FurCast/blob/21aac10172e6b6d69ab47af08f6b06d8b59a460a/src/deploy/cloud-run/austin/deployment-verification.md) includes the request log IDs and image digest.

![Austin Cloud Run returning real predictions over public HTTPS](docs/evidence/ms3/cloud-run/austin-https.jpg)

---

## Part 3 — Run the ML pipeline

**[MS3 change]** The Austin v2 ML pipeline is implemented in [`src/ml-workflow/austin_los/cli.py`](src/ml-workflow/austin_los/cli.py) and runs three stages in order:

1. Data Collector
2. Data Processor
3. Model Training

The pipeline DAG is defined in `pipeline(...)` and compiles to a KFP YAML before submission to Vertex AI.

### 3.1 Pipeline behavior (current implementation)

- Collector image: `us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-collector:v2`
- Processor image: `us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-processor:v2`
- Default training runtime image: `us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-trainer-runtime:v2`
- Caching is disabled (`enable_caching=False`) to force fresh execution.
- Default root paths are built from `$DATA_BUCKET/austin/v2`:
  - `raw.zip`
  - `current/clean.zip`
  - `combined/clean.zip`
  - `code/austin-los-trainer.tar.gz`
  - `model/<model>`
- Model routing is automatic in training:
  - `cox_cs` and `km_baseline` use current data
  - `lgbm` uses combined data

### 3.2 Prerequisites

From repository root:

```bash
set -a; source config/gcp.env; set +a
gcloud auth login
gcloud auth application-default login
gcloud auth configure-docker us-central1-docker.pkg.dev
```

### 3.3 Publish required component images

Publish all three component images before pipeline submission:

```bash
sh src/data-collector/docker-build-push.sh
sh src/data-processor/austin_los/docker-build-push.sh
sh src/model-training/austin_los/docker-build-push.sh
```

Notes:

- `docker-shell.sh` only builds local images for interactive use; it does **not** publish to Artifact Registry.
- Exported env vars like `AUSTIN_COLLECTOR_IMAGE` and `AUSTIN_PROCESSOR_IMAGE` are currently not consumed by the workflow code path; image names come from constants in `src/ml-workflow/austin_los/data.py`.

### 3.4 Upload training source package

The training stage expects a source package at `.../austin/v2/code/austin-los-trainer.tar.gz`:

```bash
cd src/model-training/austin_los
python cli.py --package
cd ../../..
```

Repeat this step whenever training source code changes.

### 3.5 Compile and submit the pipeline

Run from the workflow shell environment:

```bash
cd src/ml-workflow/austin_los
sh docker-shell.sh
```

Inside that shell:

```bash
python cli.py --pipeline --compile-only
python cli.py --pipeline --model cox_cs
python cli.py --pipeline --model km_baseline
python cli.py --pipeline --model lgbm
```

Useful options:

- `--project`, `--region`, `--service-account`
- `--bucket` (controls `gs://.../austin/v2` root)
- `--training-image`
- `--machine-type`
- `--seed`, `--config`, `--legacy-min-year`

### 3.6 Outputs and run record

- Compiled YAML: `/workspace/pipeline.yaml` (inside workflow container) or `outputs/austin-v2/pipeline.yaml` (outside).
- Submission metadata and status: `run-v2.json` next to the compiled YAML.
- Vertex pipeline run link is printed at submit time.

### 3.7 Known operational caveat

If submission shows:

`Output artifacts bucket "<bucket>" exists but does not belong to project "<project>"`

this is a Vertex artifacts-bucket ownership check, not a model-specific failure. Use a bucket owned by the active project for pipeline artifacts (or configure an explicit `output_artifacts_gcs_dir` in the workflow submission path).

## Part 4 — Access the API

**[MS3 change]**

| Service | Endpoint | Input | Output |
|---|---|---|---|
| Austin (`localhost:8080`) | `GET /health` | None | Startup readiness |
| Austin | `POST /predict/adoption` | Animal intake JSON and `days_in_shelter` (0–60) | Probability of adoption in the next 30 days |
| Austin | `POST /predict/remaining-stay` | Same Austin JSON | Median remaining days until any exit, or a lower bound |
| Austin | `POST /predict` | Same Austin JSON | Both Austin outputs |
| Module API (`localhost:8001`) | `POST /predict/adoption-speed` | JSON: `{"split":"validation","row":0}` | Slow-adoption probability and classification |
| Module API | `POST /predict/pawpularity` | Multipart `file`: JPEG/PNG | Photo/profile engagement score |
| Module API | `POST /predict/breed` | Multipart `file`: JPEG/PNG | Top-three breed candidates and uncertainty assessment |

For local use, check out `milestone3-runcloud`, restore the model artifacts, and start the relevant service using its guide. Send Austin requests with `Content-Type: application/json` and the [sample input](https://github.com/schen0320/AC215_FurCast/blob/59f8a98/src/deploy/cloud-run/austin/sample_request.json); use `/predict` when both outputs are needed. For the other modules, open `http://localhost:8001/docs` to submit a prepared matrix row or upload a photo interactively.

### 4.1 Example requests

Run from the repository root on `milestone3-runcloud` after starting the services:

```bash
# Austin: next-30-day adoption probability.
curl -sS http://localhost:8080/predict/adoption \
  -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json

# Austin: median remaining stay until any exit.
curl -sS http://localhost:8080/predict/remaining-stay \
  -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json

# Adoption Speed: one row from the prepared validation matrix.
curl -sS http://localhost:8001/predict/adoption-speed \
  -H 'Content-Type: application/json' -d '{"split":"validation","row":0}'

# Photo-based modules: replace the image path with a local JPEG/PNG.
curl -sS http://localhost:8001/predict/pawpularity -F 'file=@/absolute/path/pet.jpg'
curl -sS http://localhost:8001/predict/breed -F 'file=@/absolute/path/pet.jpg'
```

The Austin sample contains the intake attributes and `days_in_shelter=14`.
The adoption response includes `episode_id`, `days_in_shelter`, `horizon_days=30`, and `p_adopt_next30`.
The remaining-stay response includes the identifiers and `remaining_stay`; display a beyond-window lower bound as `76+ days`, rather than an exact estimate.

### 4.2 Unit tests

Austin unit tests isolate the HTTP handler with mocked inference. They verify each endpoint's exact output fields, validated input, rejection before inference, and generic `500` errors without internal details. The other modules' unit tests cover CLI arguments, input/image validation, and worker error/timeout mapping.

```bash
# Austin: 4 unit tests.
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin \
  -p 'test_endpoint_unit.py' -v

# Other modules: 7 unit tests.
PYTHONPATH=src/module-api uv run --locked --project src/module-api \
  python -m unittest discover -s src/module-api/tests -p 'test_unit.py' -v
```

### 4.3 Integration tests

Austin integration tests send real local HTTP requests through schema validation and production curve-output calculations. Analytical curves verify the conditional adoption probability, median remaining stay, beyond-window lower bound, invalid inputs, and consistency with `/predict` at days 0 and 60. The other modules' integration tests exercise ASGI HTTP requests, multipart uploads, CLI adapters, real subprocess execution with a fixture worker, and temporary-file cleanup.

```bash
# Austin: 5 integration tests.
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin \
  -p 'test_endpoint_integration.py' -v

# Other modules: 8 integration tests.
PYTHONPATH=src/module-api uv run --locked --project src/module-api \
  python -m unittest discover -s src/module-api/tests -p 'test_integration.py' -v
```

All 15 Austin tests (including 6 API/DVC regression tests) and all 15 other-module tests passed locally. These tests use controlled curves or prediction fixtures; they do not verify trained weights, live GCS access, or deployed Cloud Run routes. See the contract below for the recorded test environment and detailed assertions.

See the [Austin API contract](https://github.com/schen0320/AC215_FurCast/blob/59f8a98/docs/austin_api_behavior_contract.md) for startup commands, complete schemas, curl examples, error responses, and unit/integration tests. See the [module API guide](https://github.com/schen0320/AC215_FurCast/blob/59f8a98/src/module-api/README.md) for the other services' setup and tests. Cloud access and the verified revision are described in the [Austin deployment guide](https://github.com/schen0320/AC215_FurCast/blob/59f8a98/src/deploy/cloud-run/austin/deployment-verification.md); the split Austin routes and module API currently require local execution.

**Austin deployment update.** The split Austin routes are now live on Cloud Run. Use the [public HTTPS examples in Part 2](#22-call-the-public-api).
