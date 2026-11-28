# FurCast — Milestone 3

> **Change highlighting:** Additions or modifications relative to Milestone 2 are marked **[MS3 change]** throughout this README. Milestone 4 work in progress is marked **[MS4 change]** ([Part 6](#part-6--frontend-dashboard-ms4-change)).

### Summary of MS3 changes

| Area | **[MS3 change]** | Section |
|---|---|---|
| Training | Austin LOS training runs as a serverless **Vertex AI CustomJob** with **Weights & Biases** tracking; new **LightGBM landmark model** (`lgbm`) alongside `km_baseline` and `cox_cs`; combined current + legacy training package; immutable, versioned GCS data snapshots with frozen validation/test splits | [Part 1](#part-1--reproduce-training-runs) |
| Deployment | Public **Cloud Run** service using `lgbm` for 30-day adoption probability and `cox_cs` for remaining stay, deployed by image digest | [Part 2](#part-2--deploy-the-service) |
| ML pipeline | Austin v2 **Vertex AI pipeline**: Data Collector → Data Processor → Model Training, compiled to KFP YAML | [Part 3](#part-3--run-the-ml-pipeline) |
| Monitoring | **Cloud Logging** (request status/latency, startup and prediction-failure logs) and Cloud Run metrics for the deployed API, with access instructions | [Part 4](#part-4--production-monitoring) |
| API | Austin adoption probability and remaining-stay endpoints; Adoption Speed, Pawpularity, and Breed APIs | [Part 5](#part-5--access-the-api) |
| **[MS4 change]** Frontend | React shelter dashboard (mock / real modes) and the backend-for-frontend (BFF) API contract | [Part 6](#part-6--frontend-dashboard-ms4-change) |

---

## Part 1 — Reproduce training runs

**[MS3 change] What changed relative to Milestone 2**

| | Milestone 2 | Milestone 3 |
|---|---|---|
| Where training runs | Locally, inside the docker-compose workflow (`run_product_v1`: EDA → `train_baselines` → `run_eval` → landmark evaluation) | **Serverless Vertex AI CustomJob** running one training container (`los-cox-train`), one job per model |
| Experiment tracking | Files under `results/austin_los/product_v1/` plus `run_log.json`, versioned with DVC | **Weights & Biases**: every run logs config, code version, data/split hashes, Vertex job ID, metrics, plots and the model as an artifact |
| Training data | Local processed folder | **Immutable GCS snapshots** with a `manifest.json` (`--data-uri`); new combined current + legacy training package (1.4.1) |
| Models | Population average, group lookup (B0b), cause-specific Cox (M1), Ridge | `km_baseline` (= population average), `cox_cs` (= M1) and the **new `lgbm` landmark model**. B0b and Ridge are not ported |
| Evaluation | Separate scripts after training | **Computed in every training run** and logged to W&B: landmark metrics (`d0/`, `d30/`) and the new censoring-aware LOS calibration (`rmst_calib_bias_180`) |
| Model output | Model files in the results folder | `{model.joblib, preprocessor.joblib, schema.json, metrics.json, config.yaml}` in GCS. **The fitted preprocessor ships with the model** |

### 1.1 Models

The service answers two questions for each animal in care. For each one, a model was selected on validation:

| Product question | Selected model | Config | Main validation metrics | Served on Cloud Run |
|---|---|---|---|---|
| ① How many more days is this animal likely to stay? | `cox_cs`: cause-specific Cox model for adoption vs. other exits, giving full survival curves. Ported from MS2; **[MS3 change]** it now fails if a cause-specific model collapses to all-zero coefficients (`fail_on_degenerate_cause`), and refits an early-stopped regularisation path in chunks | [`cox_cs.yaml`](src/model-training/austin_los/configs/cox_cs.yaml) | **Primary:** `median_exceed_rate` (target 0.5), `c_index`; **secondary:** `rmst_calib_bias_180`. Definitions: [served median metrics](src/model-training/austin_los/README.md#served-median-metric-definitions) | ✅ (MS2 file `M1.joblib`, numerically identical to run `jdimt3hz`) |
| ② What is the probability it is adopted in the next 30 days? | **[MS3 change]** `lgbm` (new): LightGBM landmark model for P(adoption in (*d*, *d*+30] \| still in care at day *d*) | [`lgbm.yaml`](src/model-training/austin_los/configs/lgbm.yaml) | `d0/auc_adopt_30d`: does the model rank likely adoptions higher; `d0/brier_adopt_30d` and `d0/bss_adopt_30d`: probability accuracy and its gain over the baseline; `d0/citl_adopt_30d`: overall calibration (mean predicted minus observed probability; 0 = calibrated) | ✅ (run `dgc7360k`, [Part 2](#part-2--deploy-the-service)) |
| Reference | `km_baseline`: the same population-average curve for every animal. Ported from MS2 | [`km_baseline.yaml`](src/model-training/austin_los/configs/km_baseline.yaml) | Baseline for skill scores (BSS = 0, AUC = C = 0.5 by construction) | — |

- **What `d0/` and `d30/` mean:** metrics are computed for animals still in care at day 0 (intake) and at day 30. This matches how the product is used, which is re-scoring animals while they wait.
- **How censoring is handled:** censored stays are handled with inverse-probability-of-censoring weights (IPCW).

**[MS3 change]** `lgbm` stacks animals in care at landmarks *d* = 0, 14, 30, 60 and labels adoption within (*d*, *d*+30]; training rows, features and labels are in the [module README](src/model-training/austin_los/README.md#selected-lgbm-run-rows-features-and-labels).

**Why each model was selected, and why it uses its data:**
- **`cox_cs` is selected for ① for its ranking and its full curves**, which are needed to compute the remaining stay at any day *d* in care. It is not selected for level calibration: on validation its served median is no better calibrated than `km_baseline`'s (`median_exceed_rate` 0.364 vs 0.363 at day 0; 1.5).
- **`lgbm` uses the combined data** (small gains on every adoption metric; table in 1.5).
- **`cox_cs` stays on current-only data.** On combined data its LOS over-prediction grows from +5.6 to +9.1 days.

All runs use seed 42. `cox_cs` selects its regularisation strength (alpha) on validation, and `lgbm` early-stops on validation; W&B tags `alpha_on_val` and `hparams_on_val` mark this. So validation metrics are somewhat optimistic. **Test data is never loaded during training or model selection.**

### 1.2 Experiment tracking with Weights & Biases

**[MS3 change]** Every training run, local or on Vertex AI, is tracked in W&B.

- **Project:** entity `furcast215`, project `furcast215`, hosted at
  <https://forge.coreweave.com/wandb/furcast215/furcast215>.
- **Setup:** nothing needs to be configured per run.
  - **On Vertex AI**, the container reads the W&B API key from **Secret Manager** (`wandb-api-key`) using the job's service account. The key is never in the image, the job spec or the repository.
  - **Locally**, the same code uses `WANDB_API_KEY` if it is set; otherwise it reads the same secret through your gcloud application-default credentials.
  - `--no-wandb` disables tracking for offline development.
- **What each run records:**

| Recorded as | Contents |
|---|---|
| Config | `model`, `seed`, all hyperparameters, `git_sha` (= image tag), `vertex_job_id`, `data_uri`, `data_version`, `data_md5`, `data_manifest`, `split_ids_md5`, `legacy_min_year` and training rows per source |
| Summary metrics | `val/…` metrics, including the landmark metrics `val/d0/…` and `val/d30/…` |
| Plots | Calibration (landmark and RMST), predicted vs. observed curves (`cox_cs`), feature importance (`lgbm`) |
| Model artifact | `austin_los-<model>`: the same 5 files that are written to GCS. **The selected versions (`cox_cs` from `jdimt3hz`, `lgbm` from `dgc7360k`) carry the alias `production`**. Cloud Run serves `lgbm` for 30-day adoption probability and `cox_cs` for median remaining stay. See [Part 2](#part-2--deploy-the-service). |
| Tags | `austin_los`, `<model>`, `vertex` or `local`, plus `alpha_on_val` / `hparams_on_val`; pipeline runs add tags through `WANDB_EXTRA_TAGS` |

- **Comparing runs:** in the runs table, filter on the tag `vertex`, then group or colour by `config.model` and `config.data_uri`. Compare `val/d0/auc_adopt_30d`, `val/d0/bss_adopt_30d` and `val/rmst_calib_bias_180`. Runs replaced by a later version are tagged `superseded`.

### 1.3 Serverless training on Vertex AI [MS3 change]

```text
code + uv.lock ──build_push.sh──> training image in Artifact Registry (tag = Git short SHA; no data, models or secrets)
                                        │
submit_vertex_job.py ──> Vertex AI CustomJob (n1-standard-4, service account furcast-ml)
                                        │  runs: los-cox-train --model … --config … --data-uri gs://…snapshot… --output-uri gs://…
                                        ├──> reads the data snapshot from GCS and checks it against manifest.json
                                        ├──> logs config, metrics, plots and the model artifact to W&B
                                        └──> writes {model, preprocessor, schema, metrics, config} to gs://ac215-furcast/models/austin_los/<model>/<wandb_run_id>/
```

**How this relates to the pipeline in [Part 3](#part-3--run-the-ml-pipeline).** The reference and selected models in 1.5 were trained with this standalone CustomJob path: image `austin-los-train:b75cb47`, built by [`scripts/build_push.sh`](src/model-training/austin_los/scripts/build_push.sh), with outputs under `gs://ac215-furcast/models/austin_los/<model>/<wandb_run_id>/`. Part 3 is the automated pipeline: it rebuilds the data and trains with a different image (`austin-trainer-runtime:v2`, built by [`docker-build-push.sh`](src/model-training/austin_los/docker-build-push.sh) together with the `austin-training:v2` controller image, which runs `cli.py` to package the training source or submit a training job manually and is not used by the pipeline) and writes to a fixed output root, `$DATA_BUCKET/austin/v2/model/<model>`.

#### Prerequisites

Tools: `gcloud`, Docker with `buildx`, `uv`. Shared, non-secret settings are committed in [`config/gcp.env`](config/gcp.env): `PROJECT_ID`, `REGION`, `DATA_BUCKET`, `AR_REPO`, `SERVICE_ACCOUNT`, `WANDB_ENTITY`, `WANDB_PROJECT`, `WANDB_SECRET_NAME`. Run from the repository root:

```bash
set -a; source config/gcp.env; set +a
gcloud auth login
gcloud auth application-default login
gcloud auth configure-docker us-central1-docker.pkg.dev
uv sync --project src/model-training/austin_los
```

#### One-time GCP setup (already done for project `ac215-508611`)

- **APIs enabled:** Vertex AI API (`aiplatform.googleapis.com`), Artifact Registry, Cloud Run, Cloud Build, Secret Manager.
- **Artifact Registry:** Docker repository `furcast215` in `us-central1`.
- **Service account** `furcast-ml@ac215-508611.iam.gserviceaccount.com`:
  - project roles: `roles/aiplatform.user`, `roles/storage.objectAdmin`, `roles/artifactregistry.reader`, `roles/secretmanager.secretAccessor`, `roles/logging.logWriter`;
  - plus `roles/iam.serviceAccountUser` on itself, which a pipeline step needs in order to submit CustomJobs as this account.
- **Secret** `wandb-api-key` in Secret Manager.

#### Step 1 — Choose the training image

- **To reproduce the reference runs exactly**, use the image they were trained with. It is already in Artifact Registry:

  ```bash
  IMG=$AR_REPO/austin-los-train:b75cb47   # digest sha256:556122ce1b6d1f2f7574d56035e04c63762647b2ab63956ce2f8f1687655fbfc
  ```

- **For new experiments**, build an image from your current commit. The tag is the Git short SHA, and the script warns if there are uncommitted changes:

  ```bash
  IMG=$(bash src/model-training/austin_los/scripts/build_push.sh)
  ```

#### Step 2 — Submit Vertex AI CustomJobs

These commands reproduce the reference runs in 1.5:

```bash
cd src/model-training/austin_los
CURRENT=gs://ac215-furcast/processed/austin_los/current_competing/v1
COMBINED=gs://ac215-furcast/processed/austin_los/combined_competing/v1

# ① remaining LOS (selected, served on Cloud Run): current-only data
uv run python scripts/submit_vertex_job.py --image "$IMG" --model cox_cs \
  --config configs/cox_cs.yaml --data-uri "$CURRENT" --run-name cox_cs-v1-vertex

# ② P(adopted within 30 days) (selected, served on Cloud Run): combined data, legacy rows from 2020 on
uv run python scripts/submit_vertex_job.py --image "$IMG" --model lgbm \
  --config configs/lgbm.yaml --data-uri "$COMBINED" --legacy-min-year 2020 \
  --run-name lgbm-combined-v1-legacy2020-vertex

# baseline (optional)
uv run python scripts/submit_vertex_job.py --image "$IMG" --model km_baseline \
  --config configs/km_baseline.yaml --data-uri "$CURRENT" --run-name km-v1-vertex

# comparison (optional): lgbm on current-only data, same image as the selected runs
uv run python scripts/submit_vertex_job.py --image "$IMG" --model lgbm \
  --config configs/lgbm.yaml --data-uri "$CURRENT" --run-name lgbm-v1-b75cb47-vertex

# comparison (optional): cox_cs on combined data
uv run python scripts/submit_vertex_job.py --image "$IMG" --model cox_cs \
  --config configs/cox_cs.yaml --data-uri "$COMBINED" --run-name cox_cs-combined-v1-vertex
```

**Job configuration** (defaults in [`scripts/submit_vertex_job.py`](src/model-training/austin_los/scripts/submit_vertex_job.py)):

| Setting | Value |
|---|---|
| Job type | Vertex AI CustomJob, 1 replica, custom container (`ENTRYPOINT los-cox-train`) |
| Region / machine | `us-central1` / `n1-standard-4` (override with `--machine-type`) |
| Service account | `$SERVICE_ACCOUNT` (`furcast-ml`) |
| Staging bucket | `$DATA_BUCKET/vertex-staging` (override with `--staging-bucket`) |
| Container arguments | `--model`, `--config` (path inside the image, e.g. `configs/lgbm.yaml`), `--data-uri`, `--output-uri` (default `$DATA_BUCKET/models/austin_los`), `--run-name`, optional `--seed` (default 42) and `--legacy-min-year` |
| Environment passed to the container | `PROJECT_ID`, `WANDB_ENTITY`, `WANDB_PROJECT`, `WANDB_SECRET_NAME`. **No secrets**: the key is read from Secret Manager inside the job |
| Outputs | `<output-uri>/<model>/<wandb_run_id>/{model.joblib, preprocessor.joblib, schema.json, metrics.json, config.yaml}`, also logged as the W&B artifact `austin_los-<model>` |
| Runtime | `cox_cs` about 2 min on current data (5 min on combined); `lgbm` and `km_baseline` under 1 min; plus about 3 min of provisioning |

The submitter returns as soon as the job is created, and prints the job resource name and the console URL. To monitor a job:

```bash
gcloud ai custom-jobs describe <JOB_ID> --region=$REGION --format="value(state)"
gcloud ai custom-jobs stream-logs <JOB_ID> --region=$REGION
```

#### Reproducing a run exactly, and checking it

A run is fully determined by four things: the **image** (Git SHA), the **data snapshot** (`--data-uri`), the **config** (including `--legacy-min-year`) and the **seed**. All four are recorded in the W&B run config, so any reference run can be resubmitted with the submit command above, using the values recorded in its W&B run config.

To check a reproduction, compare its `metrics.json` with the reference run in 1.5. Runs on the same image and data agree to floating-point precision:
- reruns of the same configuration differed by at most 1e-5;
- `cox_cs` v1 was identical to 0.0 across reruns.

#### Local run (optional, development only)

```bash
cd src/model-training/austin_los
uv run los-cox-train --model cox_cs --config configs/cox_cs.yaml \
  --data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1 \
  --output-uri /tmp/austin_out --no-wandb
```

### 1.4 Data snapshots and splits

**[MS3 change]** Processed data is versioned with DVC and published as **immutable GCS snapshots** with `scripts/publish_processed.sh <version>`; publishing refuses to overwrite an existing version. Each snapshot has a `manifest.json` (data version, Git SHA, DVC md5, per-file md5, split-ID hashes). Training reads only these snapshots via `--data-uri`.

Splits are temporal and fixed in `furcast_data.py` (`CURRENT_CUTOFFS`): train intakes before 2026-01-01, validation 2026-01-01 to 2026-07-01, test from 2026-07-01 up to the data snapshot at `2026-10-11T19:00:00-05:00` (America/Chicago). Each split censors outcomes at its own cutoff: 2026-01-01 for train, 2026-07-01 for validation and the snapshot time for test. **Split-boundary exclusion:** an animal with intakes in more than one split period is excluded from all splits (`animal_crosses_time_boundary`, 460 current episodes), so no `animal_id` is shared between splits. Validation/test episode IDs are frozen in [`splits/`](src/model-training/austin_los/splits/) and verified at load time. **Test data is not loaded in the default job** and is reserved for a final, pre-specified evaluation. See the [Austin LOS training README](src/model-training/austin_los/README.md) for details.

#### 1.4.1 Preprocessing changes from Milestone 2 to Milestone 3

**[MS3 change]** MS3 adds a separately versioned `combined_competing/v1` package: legacy records are cleaned, aligned to the current intake-feature schema and added **only to training**. It is published at `gs://ac215-furcast/processed/austin_los/combined_competing/v1/`; the release checks (DVC recovery, independent GCS download, checksums, real training-loader runs) are logged in [`docs/austin_ms3_evidence/formal-release-20261110/`](docs/austin_ms3_evidence/formal-release-20261110/). The selected `lgbm` trains on it with `legacy_min_year: 2020` (63,065 of the 166,910 training episodes) and must be served with the 90-column `preprocessor.joblib` from its own model directory. Legacy episode construction, labels and censoring, reproduction commands and limitations are in the [module README](src/model-training/austin_los/README.md#combined-training-package-details).

| | Milestone 2: `current_competing` | Milestone 3: `combined_competing/v1` |
|---|---|---|
| Training population | 7,398 current episodes | 7,398 current + 159,512 legacy = **166,910 training episodes** |
| Legacy rows | Not in the package | Training only; no legacy episodes in validation/test |
| Validation / test | Frozen: **5,755** / **3,440** | Unchanged: same membership, order and label bytes |
| Feature columns | **86**, preprocessing fit on current train only | **90**, preprocessing refit on combined train only; validation/test re-transformed |

### 1.5 Reference runs (evidence)

All of these runs were trained on Vertex AI and tracked in W&B. The metrics are on the frozen validation split (5,755 episodes).

| Role | Model | Training data | W&B run | Image | `d0/brier_adopt_30d` ↓ | `d0/bss_adopt_30d` ↑ | `d0/auc_adopt_30d` ↑ | `d0/citl_adopt_30d` (0 = calibrated) | `rmst_calib_bias_180` (days, 0 = calibrated) | Served on Cloud Run |
|---|---|---|---|---|---|---|---|---|---|---|
| **Selected for ①** remaining LOS | `cox_cs` | `current_competing/v1` | [cox_cs-v1-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/jdimt3hz) (`jdimt3hz`) | `b75cb47` | 0.194 | 0.100 | 0.695 | −0.034 | +5.6 | ✅ (answers ①) |
| **Selected for ②** P(adopted ≤ 30 days) | `lgbm` | `combined_competing/v1`, legacy ≥ 2020 | [lgbm-combined-v1-legacy2020-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/dgc7360k) (`dgc7360k`) | `b75cb47` | **0.162** | **0.256** | **0.814** | −0.039 | — (no curves) | ✅ (answers ②) |
| Baseline | `km_baseline` | `current_competing/v1` | [km-v1-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/y8eveyni) (`y8eveyni`) | `b75cb47` | 0.216 | 0 | 0.500 | −0.013 | +6.6 | — |
| Comparison | `lgbm` | `current_competing/v1` | [lgbm-v1-b75cb47-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/h2pz8nlj) (`h2pz8nlj`) | `b75cb47` | 0.163 | 0.243 | 0.809 | −0.042 | — | — |
| Comparison | `cox_cs` | `combined_competing/v1` | [cox_cs-combined-v1-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/viy10xh7) (`viy10xh7`) | `b75cb47` | 0.194 | 0.102 | 0.688 | +0.000 | +9.1 | — |

| Model | W&B run | Vertex job ID | `d30/citl_adopt_30d` (0 = calibrated) |
|---|---|---|---|
| `cox_cs` (`current_competing/v1`) | `jdimt3hz` | `7750220321868742656` | +0.053 |
| `lgbm` (`combined_competing/v1`, legacy ≥ 2020) | `dgc7360k` | `3906960989861445632` | +0.016 |
| `km_baseline` (`current_competing/v1`) | `y8eveyni` | `1985612798834507776` | +0.090 |
| `lgbm` (`current_competing/v1`) | `h2pz8nlj` | `205538657837252608` | +0.054 |
| `cox_cs` (`combined_competing/v1`) | `viy10xh7` | `716160653869449216` | −0.022 |

*CITL (calibration-in-the-large) = mean predicted P(adopted within 30 days) minus the observed Aalen-Johansen adoption probability, for animals in care at the landmark ([`evaluate.py`](src/model-training/austin_los/evaluate.py)); negative = under-predicts adoption, 0 = calibrated.*

How to read the table:
- **Adoption probability (②):** `lgbm` clearly beats the baseline and `cox_cs` on Brier, BSS and AUC. Cloud Run now serves `lgbm` for ② ([2.4](#24-verification)). Its validation `d0/auc_adopt_30d` is 0.814, compared with 0.695 for the Cox adoption curve used in the previous revision. Its day-0 CITL (−0.039) is further from 0 than the baseline's (−0.013): on average it predicts about 4 percentage points too low at intake.
- **Remaining LOS (①):** `cox_cs` over-predicts the average stay by about 5.6 days. `km_baseline`, which uses no features, has `rmst_calib_bias_180 = +6.6` days too, and its `d0/citl_adopt_30d = −0.013` (it under-predicts adoption on validation). Both fit the temporal shift, so most of the `cox_cs` bias comes from the temporal shift (shorter stays in the first half of 2026 than in the training period) rather than from the model; see "Known issue" in the [module README](src/model-training/austin_los/README.md).
- **Limitations:** the served median is too long at intake (`median_exceed_rate` 0.364, target 0.5) and too short for animals still in care at day 30 (0.569; also `d30/rmst_calib_bias_180 = −8.8` days). At day 30, 18 animals (2%) get the "60+ days" lower bound, but only 23% of them actually stay more than 60 days. This matters because the product re-scores animals while they wait ([Next steps](#next-steps)).

#### Served remaining-stay median (what the API returns)

**[MS3 change]** The API returns the **median remaining stay until any exit**, not the 180-day restricted mean used by `rmst_calib_bias_180`. [`scripts/eval_served_median.py`](src/model-training/austin_los/scripts/eval_served_median.py) evaluates exactly that output on the frozen validation split. It calls the API's own prediction functions (`predict_animals` → `prediction_outputs`), including the 0–90-day curve grid and the rule that a median beyond the grid is reported only as a lower bound of 90 − *d* days. The run also checks that the served MS2 file `M1.joblib` gives medians identical to `jdimt3hz` for every validation animal. The test split is not loaded.

```bash
cd src/model-training/austin_los
uv run python scripts/eval_served_median.py --check-served-m1   # add --no-wandb to skip logging
```

| Model | Landmark | Animals (median / lower bound only) | `median_exceed_rate` (target 0.5) | `c_index` ↑ (0.5 = random) | Median of predicted medians | KM median of observed remaining stay |
|---|---|---|---|---|---|---|
| `cox_cs` | day 0 | 5,755 / 0 | 0.364 | 0.585 | 15 days | 8 days |
| `km_baseline` | day 0 | 5,755 / 0 | 0.363 | 0.5 by construction | 13 days | 8 days |
| `cox_cs` | day 30 | 863 / 18 | 0.569 | 0.558 | 27 days | 34 days |
| `km_baseline` | day 30 | 881 / 0 | 0.558 | 0.5 by construction | 26 days | 34 days |

`cox_cs` ranks animals better than chance at both landmarks, but its level is off in the same direction as `km_baseline`'s, consistent with the 2026 shift toward shorter stays; the two metrics are defined in the [module README](src/model-training/austin_los/README.md#served-median-metric-definitions).

| At intake (day 0) | Still in care at day 30 |
|---|---|
| ![Served median vs observed at day 0](docs/evidence/ms3/austin_pipeline/served_median/served_median_calibration_d0.png) | ![Served median vs observed at day 30](docs/evidence/ms3/austin_pipeline/served_median/served_median_calibration_d30.png) |

*Deciles of the predicted median (x: median prediction per decile) against the Kaplan-Meier median of the observed remaining stay (y). `km_baseline` predicts one value, so it is a single point. Metrics, deciles and plots: [`served_median_metrics.json`](docs/evidence/ms3/austin_pipeline/served_median/served_median_metrics.json); W&B eval run [`tg7jv43q`](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/tg7jv43q) (`job_type=eval`, tags `austin_los`, `eval`, `served_median`).*

#### Evidence: training runs tracked in W&B

W&B run overview pages, exported as PDF (run state Finished, tag `vertex`, Vertex worker hostname `cmle-training-workerpool0-…`, config and validation summary): [cox_cs-v1-vertex (PDF)](docs/evidence/ms3/austin_pipeline/wandb_cox_cs-v1-vertex_overview.pdf) · [lgbm-combined-v1-legacy2020-vertex (PDF)](docs/evidence/ms3/austin_pipeline/wandb_lgbm-combined-v1-legacy2020-vertex_overview.pdf)

![W&B runs table comparing the five reference runs](docs/evidence/ms3/austin_pipeline/wandb_runs_comparison.png)

*W&B runs table: the five reference runs in 1.5, all trained on Vertex AI with image `b75cb47`. Adding legacy training data helps `lgbm` slightly (AUC 0.809 → 0.814) but increases the bias of `cox_cs` (`rmst_calib_bias_180` +5.6 → +9.1 days), which is why each selected model uses its data. Validation plots: [module README](src/model-training/austin_los/README.md#validation-plots-wb).*

### 1.6 Multi-GPU / distributed training

**Not applicable.** All three models are CPU models on tabular data. The largest job, `cox_cs` on the 166,910-episode combined training set with 90 features, finishes in about 5 minutes on a single `n1-standard-4`, and the selected runs take 2 minutes or less. Multi-GPU or distributed training would add cost and complexity without a meaningful speed-up. `--machine-type` is available if a larger machine is ever needed.

---

## Part 2 — Deploy the service

**[MS3 change]** The public Austin API serves LightGBM for adoption in the next 30 days given the animal is still in care on day `d`, and `cox_cs` (MS2 file `M1.joblib`) for the median remaining stay until any exit.

| Area | What changed in MS3 |
|---|---|
| Serving | Added a public HTTPS service and a startup check that runs both models before accepting requests. |
| Inference | Kept the MS2 `cox_cs` artifact (`M1.joblib`) for remaining stay. Added a separately loaded LightGBM model and its own preprocessor for adoption probability. |
| Release | Built and tested the container in Cloud Shell, pushed it to Artifact Registry, deployed by digest and checked a tagged revision before moving traffic. |

### 2.1 Cloud Run configuration

| Setting | Value |
|---|---|
| Remaining stay | `cox_cs` uses `M1.joblib` (`results/austin_los/product_v1.dvc`) and its 86-column preprocessor (`austin_current_competing.dvc`). See [1.5](#served-remaining-stay-median-what-the-api-returns) for the comparison with W&B run [`jdimt3hz`](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/jdimt3hz). |
| 30-day adoption probability | `lgbm` run [`dgc7360k`](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/dgc7360k), with its own preprocessor and schema at `gs://ac215-furcast/models/austin_los/lgbm/dgc7360k`. |
| Project / region | `ac215-508611` / `us-central1` |
| Service / verified revision | `furcast-austin-los` / `furcast-austin-los-00004-qeg` (100% of traffic at verification) |
| HTTPS URL | <https://furcast-austin-los-kfdpaun62a-uc.a.run.app> |
| Access | Public invocation. Teaching staff can call the API without a Google Cloud account. |
| Runtime service account | `furcast-ml@ac215-508611.iam.gserviceaccount.com` |
| Runtime limits | 1 vCPU, 1 GiB memory, concurrency 1, 60-second timeout |
| Scaling / billing | 0–2 instances, request-based billing |
| Startup probe | HTTP `/health` on port `8080`, every 10 seconds with a 2-second timeout and an 18-failure threshold |

#### Model loading at startup

The image contains the API and locked Python dependencies. The runtime service account reads the model files from Cloud Storage when an instance starts.

- **Cox.** `AUSTIN_DVC_REMOTE` points to `gs://ac215-furcast/austin-los`. The loader uses the two DVC manifests to retrieve M1 and its fitted preprocessor and checks each file against its DVC hash.
- **LightGBM.** `AUSTIN_ADOPTION_MODEL_URI` points to the run directory above. The loader checks the preprocessor SHA-256 and matches the ordered features against the model and serving schema. The 90 transformed intake features are followed by `landmark_day=d` and `age_at_landmark_days=age_days_approx+d`. Null intake age stays missing.

The API reports ready after the sample prediction succeeds with both model pairs.

### 2.2 Call the public API

A quick check of the public service with a sample dog that has been in the shelter for 14 days. `POST /predict` returns both results; all routes, request fields and responses are in [Part 5](#part-5--access-the-api).

```bash
url=https://furcast-austin-los-kfdpaun62a-uc.a.run.app
sample='{"episode_id":"furcast-cloud-run-smoke","species":"Dog","intake_type":"Stray","intake_condition":null,"sex_at_intake":"Male","breed_at_intake":"American Pit Bull Terrier","color_at_intake":"White","age_days_approx":730,"intake_month":3,"days_in_shelter":14}'

curl -fsS "$url/health"
printf '\n'
curl -fsS "$url/predict" -H 'Content-Type: application/json' --data-binary "$sample"
```

### 2.3 Redeploy the verified image

#### Prerequisites

Use Cloud Shell with `gcloud` and `jq` from the repository root. The deployer needs permission to update the service, read the registry image and use the runtime service account. The runtime account needs read access to the two model locations in [2.1](#21-cloud-run-configuration). The [deployment scripts](src/deploy/cloud-run/austin/) read the project, region, registry, bucket and service account from the shared configuration. Use the scripts from the same checkout as this README.

```bash
source config/gcp.env
```

#### Step 1 — Select the image

Use the tested image digest to redeploy the same container. The model paths are in [2.1](#21-cloud-run-configuration), and the [release record](src/deploy/cloud-run/austin/deployment-verification.md#model-artifact-checks) lists the verified files and their checksums. Save the current revision so traffic can be restored if needed.

```bash
service=furcast-austin-los
image="$AR_REPO/$service@sha256:f1a0b7afda7a827d82d69c4aa7551bd9d33ec212ab0f3fdfbd603b7fedfd18db"
source_revision=d207fc7
previous=$(gcloud run services describe "$service" --project "$PROJECT_ID" --region "$REGION" --format=json |
  jq -er '.status.traffic[] | select(.percent == 100) | .revisionName')
```

#### Step 2 — Deploy and test a tagged revision

The tag provides a URL for the candidate while the current revision continues serving traffic. The update keeps the service's existing public access policy.

```bash
tag="ms3-$(date -u +%Y%m%d%H%M%S)"
FURCAST_IMAGE="$image" FURCAST_DEPLOY_TAG="$tag" FURCAST_SOURCE_REVISION="$source_revision" \
  bash src/deploy/cloud-run/austin/deploy.sh --update

state=$(gcloud run services describe "$service" --project "$PROJECT_ID" --region "$REGION" --format=json)
revision=$(jq -er --arg tag "$tag" '.status.traffic[] | select(.tag == $tag) | .revisionName' <<< "$state")
tag_url=$(jq -er --arg tag "$tag" '.status.traffic[] | select(.tag == $tag) | .url' <<< "$state")
```

#### Step 3 — Move traffic and check the public URL

The tagged checks must pass before promotion. After promotion, the smoke test runs again against the permanent URL.

```bash
FURCAST_ACCESS=public FURCAST_URL="$tag_url" bash src/deploy/cloud-run/austin/smoke.sh &&
  gcloud run services update-traffic "$service" --project "$PROJECT_ID" --region "$REGION" \
    --remove-tags "$tag" --to-revisions "$revision=100" &&
  FURCAST_ACCESS=public bash src/deploy/cloud-run/austin/smoke.sh
```

If the permanent URL fails verification, restore traffic to the previous revision:

```bash
gcloud run services update-traffic "$service" --project "$PROJECT_ID" --region "$REGION" \
  --to-revisions "$previous=100"
FURCAST_ACCESS=public bash src/deploy/cloud-run/austin/smoke.sh
```

#### Build an image from changed source

In Cloud Shell with Docker, build the Linux AMD64 image and run the Austin tests in it. Use the [real-model container check](src/deploy/cloud-run/austin/README.md#verify-the-image-before-deployment) to mount both artifact pairs and verify inference before pushing.

```bash
deploy_dir=src/deploy/cloud-run/austin
docker build --platform linux/amd64 -f "$deploy_dir/Dockerfile" -t furcast-austin-los:local .
docker run --rm --entrypoint python \
  --mount "type=bind,source=$PWD/$deploy_dir,target=/app/$deploy_dir,readonly" \
  furcast-austin-los:local -m unittest discover -s "/app/$deploy_dir" -v
```

With write access to Artifact Registry, push the tested image and use its digest in Steps 2 and 3:

```bash
source_revision=$(git rev-parse --short HEAD)
image_tag="$AR_REPO/$service:ms3-$source_revision"
gcloud auth configure-docker "${AR_REPO%%/*}" --quiet
docker tag furcast-austin-los:local "$image_tag"
docker push "$image_tag"
digest=$(gcloud artifacts docker images describe "$image_tag" --project "$PROJECT_ID" \
  --format='value(image_summary.digest)')
image="$AR_REPO/$service@$digest"
```

### 2.4 Verification

All 17 Austin tests passed in the release container, including regression checks for the LightGBM feature construction, Cox output routing and mismatched preprocessor hashes. We also ran the container with both real artifact pairs and checked a request with null intake age.

On the tagged revision and permanent HTTPS URL, the four cases below matched direct predictions from both models. Each uses the same intake record and changes only `days_in_shelter`.

| `days_in_shelter` | LightGBM adoption probability | Cox median remaining stay |
|---:|---:|---:|
| 0 | 0.218804 | 28 days |
| 14 | 0.259597 | 47 days |
| 30 | 0.243357 | 46 days |
| 60 | 0.229983 | At least 30 days |

[`smoke.sh`](src/deploy/cloud-run/austin/smoke.sh) also checked readiness, matching split and combined responses, and `422` for empty input. The full day-14 response is in [5.1](#51-example-requests).

The [release record](src/deploy/cloud-run/austin/deployment-verification.md) includes the request log IDs and image digest.

![Austin Cloud Run returning LightGBM adoption probability and Cox remaining stay over public HTTPS](docs/evidence/ms3/cloud-run/austin-lightgbm-https.jpg)

---

## Part 3 — Run the ML pipeline

**[MS3 change]** The Austin v2 ML pipeline is implemented in [`src/ml-workflow/austin_los/cli.py`](src/ml-workflow/austin_los/cli.py) and runs three stages in order:

1. Data Collector
2. Data Processor
3. Model Training

The pipeline DAG is defined in `pipeline(...)` and compiles to a KFP YAML before submission to Vertex AI.

**How this relates to Part 1.** The pipeline is the automated path. The models in [1.5](#15-reference-runs-evidence), including both served models (`cox_cs` and `lgbm`), come from the standalone CustomJob path in [1.3](#13-serverless-training-on-vertex-ai-ms3-change), which reads the frozen `v1` snapshots. The pipeline does **not** use those snapshots: the Data Collector downloads fresh data from the City of Austin open-data API (`data.austintexas.gov`, 4 datasets) on every run, and the Data Processor applies the same `CURRENT_CUTOFFS` as 1.4 but re-derives the splits and writes new `v2` split-ID lists. Pipeline runs therefore train and validate on different data (for example 7,399 training and 5,745 validation episodes, against 7,398 and 5,755 in `v1`), so **their metrics are not comparable to 1.5**.

- **W&B:** pipeline training logs to the same W&B project as [1.2](#12-experiment-tracking-with-weights--biases). Each run is named `austin-v2` and gets the extra tags `pipeline` and `furcast-austin-ml` (through `WANDB_EXTRA_TAGS`) on top of the usual tags.
- **`lgbm` legacy data:** the pipeline's `--legacy-min-year` defaults to empty, so the flag is not passed and `configs/lgbm.yaml` applies `legacy_min_year: 2020`, the same as the selected `lgbm` in 1.1. The pipeline `lgbm` runs in W&B record 2020.
- **Mutable outputs:** unlike the Git-SHA image tags in 1.3, the `:v2` image tags are mutable (each `docker-build-push.sh` run replaces them), and every run overwrites the fixed output paths under `$DATA_BUCKET/austin/v2/`, including `model/<model>`. The W&B run config (`git_sha`, `data_md5`) is the durable record of what a pipeline run used.
- **Evidence:** Vertex pipeline run `furcast-austin-v2-20261111060124` (`--model lgbm`) succeeded with all three stages; its training CustomJob `austin-v2-lgbm` (`6507218028621463552`) is W&B run [`l9degzat`](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/l9degzat). Completed DAG:

  ![Completed Vertex AI pipeline DAG for furcast-austin-v2-20261111060124](docs/evidence/ms3/pipeline/dag-furcast-austin-v2-20261111060124.png)

  *3/3 steps succeeded, serverless, `us-central1`, service account `furcast-ml`, about 13 min.*

### 3.1 Pipeline behavior (current implementation)

- Collector image: `us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-collector:v2`
- Processor image: `us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-processor:v2`
- Default training runtime image: `us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-trainer-runtime:v2`. The pipeline's Model Training step itself runs on `python:3.12-slim` (shown in the DAG): it only submits a Vertex AI CustomJob and waits for it, and that CustomJob trains on `austin-trainer-runtime:v2` using the uploaded source package. The `austin-training:v2` controller image built by `docker-build-push.sh` runs `cli.py` (`--package` or `--train`) for manual runs; it is not used by the pipeline.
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

Same as [1.3 Prerequisites](#prerequisites).

### 3.3 Publish required component images

Publish all three component images before pipeline submission:

```bash
sh src/data-collector/docker-build-push.sh
sh src/data-processor/austin_los/docker-build-push.sh
sh src/model-training/austin_los/docker-build-push.sh
```

Notes:

- `docker-shell.sh` only builds local images for interactive use; it does **not** publish to Artifact Registry.
- Image names come from constants in the workflow code; see [Known issues](src/ml-workflow/austin_los/README.md#known-issues) in the workflow README.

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

---

## Part 4 — Production monitoring

**[MS3 change]** The deployed Austin API is monitored with **Cloud Logging** and the built-in **Cloud Run metrics**; training jobs are monitored through Vertex AI job logs and W&B.

### 4.1 What is monitored

| Source | What it records | Where |
|---|---|---|
| Cloud Run request log (`run.googleapis.com/requests`) | Every HTTP request: method, URL, status code, latency, serving revision | Cloud Logging |
| Service log (`run.googleapis.com/stderr`, written by [`server.py`](src/deploy/cloud-run/austin/server.py)) | Startup after the model loads and a sample prediction passes; one line per request with route and status; `prediction failed error_type=…` when inference raises (the client gets a generic `500`, with no internal details) | Cloud Logging |
| Startup probe | `GET /health` on port 8080; a revision only receives traffic once it is ready | Cloud Run |
| Cloud Run metrics | Request count by response code class (2xx/4xx/5xx), request latency, container instance count, CPU and memory use | Cloud Run → Metrics |
| Training and pipeline jobs | CustomJob and pipeline state and logs; per-run config, metrics and model artifacts | Vertex AI ([1.3](#13-serverless-training-on-vertex-ai-ms3-change), [3.6](#36-outputs-and-run-record)); W&B ([1.2](#12-experiment-tracking-with-weights--biases)) |

The [dual-model release log export](docs/evidence/ms3/cloud-run/austin-lightgbm-logs.json) records startup on `furcast-austin-los-00004-qeg`, four successful public requests and a `422` validation response. It includes timestamps, insert IDs, latency and the corresponding responses. The startup entry identifies `lgbm` for adoption and `cox_cs` for remaining stay. Entries from the export (`startup_logs`, `request_logs`):

```text
2026-11-11T20:21:18.280642Z  INFO:furcast.austin:startup adoption_model=lgbm remaining_stay_model=cox_cs sample_prediction=passed port=8080
2026-11-11T20:21:43.749617Z  POST /predict                  200  0.031746306s
2026-11-11T20:21:44.003825Z  POST /predict/remaining-stay   200  0.034555715s
```

| Public check | HTTP status | Cloud Logging latency |
|---|---:|---:|
| `GET /health` | 200 | 2.8 ms |
| `POST /predict` | 200 | 31.7 ms |
| `POST /predict/adoption` | 200 | 33.5 ms |
| `POST /predict/remaining-stay` | 200 | 34.6 ms |
| `POST /predict` with `{}` | 422 | 3.2 ms |

For this revision, Cloud Monitoring returned request-count and latency data for `2xx` and `4xx`, and instance, CPU and memory data. The server-error filter below returned no matching entries at verification.

### 4.2 Access logs and dashboards

Project members with log access (for example `roles/logging.viewer`) can use the console or `gcloud`. The API itself is public, but its logs are not.

- **Logs:** **Cloud Run → furcast-austin-los → Logs**, or **Logging → Logs Explorer** with the filter `resource.type="cloud_run_revision" AND resource.labels.service_name="furcast-austin-los"`.
- **Metrics dashboard:** **Cloud Run → furcast-austin-los → Metrics** (request count, latency, instances, CPU/memory).

```bash
# Recent service logs
gcloud run services logs read furcast-austin-los \
  --project ac215-508611 --region us-central1 --limit 30

# Requests with status and latency
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="furcast-austin-los" AND logName:"run.googleapis.com%2Frequests"' \
  --project ac215-508611 --limit 20 \
  --format="table(timestamp,httpRequest.requestMethod,httpRequest.requestUrl,httpRequest.status,httpRequest.latency)"

# Prediction failures and server errors
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="furcast-austin-los" AND (textPayload:"prediction failed" OR httpRequest.status>=500)' \
  --project ac215-508611 --limit 20
```

No alert policies or uptime checks are configured yet; see [Next steps](#next-steps).

The screenshot in [2.4](#24-verification) shows the public HTTPS checks together with the matching Cloud Logging entries (HTTP status and request time).

---

## Part 5 — Access the API

**[MS3 change]** The Austin API is **live on Cloud Run** at <https://furcast-austin-los-kfdpaun62a-uc.a.run.app> ([Part 2](#part-2--deploy-the-service)); the same routes run locally on `localhost:8080` for development. The module API (`localhost:8001`) is **local-only in MS3** and is not deployed.

| Service (base URL) | Endpoint | Model | Input | Output |
|---|---|---|---|---|
| Austin (Cloud Run URL above; local `localhost:8080`) | `GET /health` | — | None | Startup readiness |
| Austin | `POST /predict/adoption` | `lgbm` (landmark model) | Austin JSON (fields below) | Probability of adoption in the next 30 days |
| Austin | `POST /predict/remaining-stay` | `cox_cs` (any-exit survival curve) | Austin JSON | Median remaining days until any exit, or a lower bound |
| Austin | `POST /predict` | `lgbm` and `cox_cs` | Austin JSON | Both Austin outputs |
| Module API (local only, `localhost:8001`) | `POST /predict/adoption-speed` | Adoption Speed `baseline_v1` (`baseline_model.joblib`) | JSON: `{"split":"validation","row":0}` | Slow-adoption probability and classification |
| Module API | `POST /predict/pawpularity` | Pawpularity `baseline_v1` | Multipart `file`: JPEG/PNG | Photo/profile engagement score |
| Module API | `POST /predict/breed` | Breed identification `product_v1` (`best_model.pth`) | Multipart `file`: JPEG/PNG | Top-three breed candidates and uncertainty assessment |

**Austin request fields** (`PredictionInput` in [`prediction_schema.py`](src/model-deploy/austin_los/prediction_schema.py); unknown fields are rejected, and every field must be present):

| Field | Type | Null allowed | Allowed values |
|---|---|---|---|
| `episode_id` | string | no | at least 1 character |
| `species` | string | yes | free text (training categories, e.g. `Dog`, `Cat`) |
| `intake_type` | string | yes | free text (e.g. `Stray`) |
| `intake_condition` | string | yes | free text |
| `sex_at_intake` | string | yes | free text (e.g. `Male`) |
| `breed_at_intake` | string | yes | free text |
| `color_at_intake` | string | yes | free text |
| `age_days_approx` | number | yes | ≥ 0 |
| `intake_month` | integer | no | 1–12 |
| `days_in_shelter` | integer | no | 0–60 |

**What `remaining_stay` means.** It is the median of `cox_cs`'s any-exit survival curve, conditional on the animal still being in care at `days_in_shelter`. The curve grid ends at day 90, so when the median falls beyond it the API returns only a lower bound, `lower_bound_days = 90 − days_in_shelter` (for example `76+ days` at day 14), with `exceeds_prediction_window: true`. Part 1 validates exactly this output; see [Served remaining-stay median](#served-remaining-stay-median-what-the-api-returns).

To run the services locally, follow the [Austin deployment guide](src/deploy/cloud-run/austin/README.md) (restores `cox_cs` through DVC, loads `lgbm` from `AUSTIN_ADOPTION_MODEL_URI` or a downloaded copy in `AUSTIN_ADOPTION_MODEL_DIR`, and starts `server.py` on port 8080) and the [module API guide](src/module-api/README.md) (port 8001). For the other modules, open `http://localhost:8001/docs` to submit a prepared matrix row or upload a photo interactively.

### 5.1 Example requests

Austin requests use `Content-Type: application/json` and the [sample input](src/deploy/cloud-run/austin/sample_request.json) (a dog with `days_in_shelter=14`). Against Cloud Run:

```bash
url=https://furcast-austin-los-kfdpaun62a-uc.a.run.app   # or http://localhost:8080
curl -sS "$url/predict" -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json
```

Response from Cloud Run (HTTP 200, captured 2026-11-11):

```json
{"episode_id": "furcast-cloud-run-smoke", "days_in_shelter": 14, "horizon_days": 30, "p_adopt_next30": 0.25959706954006706, "remaining_stay": {"statistic": "median", "endpoint": "any_exit", "estimated_days": 47, "exceeds_prediction_window": false, "lower_bound_days": null}}
```

`/predict/adoption` returns `episode_id`, `days_in_shelter`, `horizon_days` and `p_adopt_next30`; `/predict/remaining-stay` returns `episode_id`, `days_in_shelter` and `remaining_stay`, with the same values. An invalid request returns HTTP 422 and lists the failing fields, for example the sample with `"days_in_shelter": 61`:

```json
{"error": "invalid prediction input", "fields": ["days_in_shelter"]}
```

Local examples, from the repository root after starting the services:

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

### 5.2 Unit tests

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

### 5.3 Integration tests

Austin integration tests send real local HTTP requests through schema validation and the production curve-output calculations, with analytical curves in place of the trained models. They verify the curve-based conditional adoption probability, median remaining stay, beyond-window lower bound, invalid inputs, and consistency with `/predict` at days 0 and 60. The served `lgbm` path (landmark features, routing of adoption to `lgbm` and remaining stay to `cox_cs`, preprocessor hash check) is covered by the regression tests in `test_cloud_run.py`. The other modules' integration tests exercise ASGI HTTP requests, multipart uploads, CLI adapters, real subprocess execution with a fixture worker, and temporary-file cleanup.

```bash
# Austin: 5 integration tests.
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin \
  -p 'test_endpoint_integration.py' -v

# Austin: 8 API, artifact and model-routing regression tests.
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin \
  -p 'test_cloud_run.py' -v

# Other modules: 8 integration tests.
PYTHONPATH=src/module-api uv run --locked --project src/module-api \
  python -m unittest discover -s src/module-api/tests -p 'test_integration.py' -v
```

All 17 Austin tests (4 unit + 5 integration + 8 API/artifact regression) passed in the release container, and all 15 other-module tests (7 unit + 8 integration) pass locally. These tests use controlled curves or prediction fixtures; they do not verify trained weights, live GCS access, or deployed Cloud Run routes. The real models and deployed routes were verified separately in [2.4](#24-verification), and the Austin model validation results are in [1.5](#15-reference-runs-evidence). See the contract below for the recorded test environment and detailed assertions.

See the [Austin API contract](docs/austin_api_behavior_contract.md) for startup commands, complete schemas, curl examples, error responses, and unit/integration tests. See the [module API guide](src/module-api/README.md) for the other services' setup and tests. Cloud access and the verified revision are described in the [Austin release record](src/deploy/cloud-run/austin/deployment-verification.md).

---

## Part 6 — Frontend dashboard [MS4 change]

**[MS4 change]** The shelter dashboard in [`src/frontend-app/my-app`](src/frontend-app/my-app) (React 19, Vite, TypeScript, Tailwind) replaces the Milestone 1 mock-up. It shows four model outputs for each animal in care and **talks only to a backend-for-frontend (BFF)**. The BFF stores the animal list and calls the model services; it is being built by the API owner from the contract below. Until it exists, the frontend runs on built-in mock data.

```text
React dashboard ──> FurCast BFF (FastAPI, compose) ──> Austin Cloud Run (lgbm + cox_cs)
                                               └──> Module API (breed + pawpularity, compose)
                                               └──> Storage (animals, photos, cached predictions)
```

| Document | Purpose |
|---|---|
| [`docs/ms4/backend_api_contract.md`](docs/ms4/backend_api_contract.md) | BFF contract v0.2: endpoints, the `predictions` object and its statuses, model-call rules (one Cloud Run request at a time, cached per day), examples |
| [`docs/ms4/openapi.yaml`](docs/ms4/openapi.yaml) | Same contract as OpenAPI 3.1; mock data and examples are tested against it |
| [`docs/ms4/frontend_inventory.md`](docs/ms4/frontend_inventory.md) | Phase 0 inventory: prototype vs. model outputs, real API fields, code/doc differences |

### 6.1 What the dashboard shows

| Output | Model | Shown as | Not |
|---|---|---|---|
| Adoption in the next 30 days, given still in care on day *d* | `lgbm` (`dgc7360k`) | Percentage, e.g. `26%` | Not the probability of eventual adoption |
| Median remaining stay until **any** exit | `cox_cs` (`M1.joblib`) | `≈ 47 days`, or `≥ 30 days` beyond the 90-day curve | Not time to adoption |
| Photo score | Pawpularity baseline (PetFinder.my, Malaysia) | `41 / 100` with the model's own note | Not an adoption probability |
| Breed candidates | EfficientNet-B3 (Oxford-IIIT Pet, 37 breeds) | Top 3 with scores and the model's uncertainty flag | Not used as a model input |

Adoption Speed is not used.

Each value carries a status: `ok`, `not_available`, `outside_model_window` (more than 60 days, so Cloud Run is not called), `no_photo` or `model_error` (the last result is kept and labelled with its day). Every status is shown as text; nothing is shown as blank or 0.

The previous prototype's priority tiers (20/10-day cut-offs), photo "issue" tags, fake AI attribute estimates and hand-written stay rules were removed. **No thresholds or colour scales are applied to model outputs.**

### 6.2 Start the frontend locally

Requires Node.js ≥ 20 and npm. No backend is needed in mock mode.

```bash
# 1. Go to the app folder (from the repository root)
cd src/frontend-app/my-app

# 2. Install dependencies (first time only, or after package-lock.json changes)
npm ci

# 3. Optional: choose the data source. Without .env.local the app runs in mock mode.
cp .env.example .env.local          # then edit VITE_API_MODE / VITE_API_BASE_URL

# 4. Start the dev server
npm run dev
```

Open the URL Vite prints, normally <http://localhost:5173>. The dashboard is at `/`; click any row to open the animal profile. Stop the server with `Ctrl+C`. After changing `.env.local`, restart `npm run dev`.

To use the real backend once the BFF is running, set this in `.env.local`:

```bash
VITE_API_MODE=real
VITE_API_BASE_URL=http://localhost:8000/api/v1   # BFF address incl. version prefix
```

| Mode | Settings | Data |
|---|---|---|
| `mock` (default) | `VITE_API_MODE=mock` | In-browser fixtures ([`src/api/mock/fixtures.ts`](src/frontend-app/my-app/src/api/mock/fixtures.ts)). Austin numbers are the four real Cloud Run results from [2.4](#24-verification), and the photo score is the real MS2 output. Breed scores are **illustrative** because no captured module-API response exists yet. New animals get `not_available` instead of invented numbers. |
| `real` | `VITE_API_MODE=real`, `VITE_API_BASE_URL=http://localhost:8000/api/v1` | The FurCast BFF (not yet implemented) |

Checks: `npm test` (Vitest), `npm run lint`, `npm run build`.

### 6.3 Pages

| Route | Page |
|---|---|
| `/` | Animals in care: sortable by every column, species filter, search, paging |
| `/animals` | All animals, including those that have exited |
| `/animals/:id` | Detail: photos (upload / cover / delete), intake record (the model inputs), four model cards (model, target, training population, caveats), profile, staff notes |
| `/intake/new` | Intake: (1) the `PredictionInput` fields (2) profile (3) description from a template, not AI (4) review & register (5) photo upload |
| `/models` | About the models: W&B runs, validation metrics, populations, limitations, research-prototype disclaimer |

**Dashboard** (animals in care, mock mode). Every prediction status is shown as text, e.g. "Outside model range", "≥ 30 days", "Model error", or a last result labelled with its day.

![Dashboard in mock mode](docs/evidence/ms4/frontend/dashboard.png)

**Animal profile**: photo, intake record (the model inputs) and the four model cards, each with model, training population and caveats.

![Animal profile page](docs/evidence/ms4/frontend/animal_profile.png)

### 6.4 Verification

| Check | Result |
|---|---|
| Unit tests: display rules, form ↔ `PredictionInput`, mock BFF rules | Passed. Field names are read from `prediction_schema.py`; dropdown values from the fitted Cox preprocessor. |
| Contract: mock responses and contract examples validated against `openapi.yaml` (Ajv) | Passed |
| Live Cloud Run smoke test (README 2.2 curl, 2 requests, 2026-11-28) | `/health` 200 (30.6 s including cold start); `/predict` 200 with `p_adopt_next30` 0.25959706954006706 and median 47 days, identical to [5.1](#51-example-requests). The response maps 1:1 into the contract ([evidence](docs/evidence/ms4/frontend/austin_cloud_run_smoke.json)). |
| Real mode with no BFF running | The page shows "Could not reach the FurCast server" instead of crashing |

### 6.5 Open items (TBD)

| Item | Owner | Status |
|---|---|---|
| BFF implementation (FastAPI in compose); storage: Firestore or SQLite | API owner | Not started; contract v0.2 awaiting review |
| Module API container (Dockerfile, bind `0.0.0.0`, model environments) | API owner | Open (contract T9) |
| `lgbm` preprocessor categories and missing-value handling (`"__MISSING__"`) | Model owner | Open (T8). The Cox preprocessor was checked locally. |
| Real breed response to replace the illustrative example | API owner | Open (T10) |
| Which profile fields, staff notes and descriptions the backend stores | Team | Open (T6). The frontend keeps them; staff notes are browser-only. |
| Version prefix, authentication, refresh strategy, async photo upload, exit reason, out-of-cohort animals | Team | Open (T2–T5, T7, T11) |

---

## Next steps

### Part 1 — Training
- **Recalibrate `cox_cs` on recent data.** Its served median is too long at intake and too short at day 30 ([1.5](#served-remaining-stay-median-what-the-api-returns)).

### Part 2 — Deployment
- **Protect the LightGBM files for each release.** The model, preprocessor and schema already sit under the per-run path `.../lgbm/dgc7360k` ([1.3](#13-serverless-training-on-vertex-ai-ms3-change)), but the objects are not write-protected. Protect them (for example with object retention) and record them with the image digest so a rollback can reload the original files. The [current release record](src/deploy/cloud-run/austin/deployment-verification.md#model-artifact-checks) lists the checksums for the files serving ②.

### Part 3 — Production monitoring
- **Alerting.** A log-based alert on the 5xx rate and a Cloud Monitoring uptime check on `/health`.
- **Drift.** Input-drift monitoring that compares incoming request features with the training snapshot. Concept drift in adoption can only be measured with a 30-day label delay.
