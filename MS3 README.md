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
| Deployment | Austin prediction API deployed as a public **Cloud Run** service (deployed by image digest, startup health check, Cloud Logging) | [Part 2](#part-2--deploy-the-service) |
| ML pipeline | Austin v2 **Vertex AI pipeline**: Data Collector → Data Processor → Model Training, compiled to KFP YAML | [Part 3](#part-3--run-the-ml-pipeline) |
| Monitoring | TODO (Part 5) | Part 5 |

**[MS3 change]** Austin is now live on Cloud Run. [Part 2](#part-2--deploy-the-service) records the deployment and its public HTTPS checks.

---

## Part 1 — Reproduce training runs

This part explains how to reproduce the Austin length-of-stay (LOS) training runs. It covers the models
([1.1](#11-models)), the experiment-tracking setup ([1.2](#12-experiment-tracking-with-weights--biases)), the Vertex AI
job configuration and the exact commands ([1.3](#13-serverless-training-on-vertex-ai-ms3-change)), the data snapshots
and splits each run reads ([1.4](#14-data-snapshots-and-splits)) and the preprocessing changes since Milestone 2
([1.4.1](#141-preprocessing-changes-from-milestone-2-to-milestone-3)), the reference runs with evidence
([1.5](#15-reference-runs-evidence)), and why multi-GPU training is not used ([1.6](#16-multi-gpu--distributed-training)).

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

The service answers two questions for each animal in care. Each one is served by a production model:

| Product question | Production model | Main validation metrics |
|---|---|---|
| ① How many more days is this animal likely to stay? | `cox_cs`: cause-specific Cox model for adoption vs. other exits, giving full survival curves and a restricted mean remaining stay | `rmst_calib_bias_180`: mean predicted stay minus the Kaplan-Meier stay, in days (0 = calibrated); `d0/auc_adopt_30d`: how well its adoption curve ranks animals by adoption in the next 30 days (no any-exit stay-time concordance metric is logged) |
| ② What is the probability it is adopted in the next 30 days? | **[MS3 change]** `lgbm`: LightGBM landmark model for P(adoption in (*d*, *d*+30] \| still in care at day *d*) | `d0/auc_adopt_30d`: does the model rank likely adoptions higher; `d0/brier_adopt_30d` and `d0/bss_adopt_30d`: probability accuracy and its gain over the baseline; `d0/citl_adopt_30d`: overall calibration (mean predicted minus observed probability; 0 = calibrated) |
| Reference | `km_baseline`: the same population-average curve for every animal | Baseline for skill scores (BSS = 0, AUC = 0.5 by construction) |

- **What `d0/` and `d30/` mean:** metrics are computed for animals still in care at day 0 (intake) and at day 30. This matches how the product is used, which is re-scoring animals while they wait.
- **How censoring is handled:** censored stays are handled with inverse-probability-of-censoring weights (IPCW).

| Model key | Config | Status |
|---|---|---|
| `km_baseline` | [`km_baseline.yaml`](src/model-training/austin_los/configs/km_baseline.yaml) | ported from MS2 |
| `cox_cs` | [`cox_cs.yaml`](src/model-training/austin_los/configs/cox_cs.yaml) | ported from MS2. **[MS3 change]** it now fails if a cause-specific model collapses to all-zero coefficients (`fail_on_degenerate_cause`), and refits an early-stopped regularisation path in chunks |
| `lgbm` | [`lgbm.yaml`](src/model-training/austin_los/configs/lgbm.yaml) | **[MS3 change] new** |

**[MS3 change] How `lgbm` is trained:**
- **Rows:** training stacks the animals in care at landmarks *d* = 0, 14, 30, 60. The production `lgbm` (`legacy_min_year: 2020`) is trained on **63,065 episodes** (7,398 current + 55,667 of the 159,512 legacy episodes), which give **111,990 labeled landmark rows** (*d* = 0: 62,395; 14: 25,448; 30: 16,505; 60: 7,642). Source: W&B config of run `dgc7360k` (`train_rows_current`, `train_rows_legacy_kept`, `landmark_stats.train`).
- **Features:** the dataset's preprocessed features (86 for `current_competing/v1`, 90 for `combined_competing/v1`), plus the landmark day and the age at the landmark.
- **Labels:** adoption within (*d*, *d*+30] is a positive. A competing exit, or still being in care, is a negative. Animals censored inside the window with no event are excluded.
- **Legacy data:** `legacy_min_year` drops legacy training rows admitted before that year. Production uses 2020, chosen by a time-based validation inside train (see the [module README](src/model-training/austin_los/README.md)).

**Why each production model uses its data:**
- **`lgbm` uses the combined data.** Compared with the same model and image (`b75cb47`) trained on current-only data, adding legacy training data slightly improves `d0/auc_adopt_30d` (0.809 → 0.814), `d0/brier_adopt_30d` (0.163 → 0.162), `d0/bss_adopt_30d` (0.243 → 0.256), `d0/citl_adopt_30d` (−0.042 → −0.039) and `d30/citl_adopt_30d` (+0.054 → +0.016); table in 1.5. The gains are small, and both runs tuned their hyperparameters on validation.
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
| Model artifact | `austin_los-<model>`: the same 5 files that are written to GCS. **The production versions carry the alias `production`** |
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

**How this relates to the pipeline in [Part 3](#part-3--run-the-ml-pipeline).** The reference and production models in 1.5 were trained with this standalone CustomJob path: image `austin-los-train:b75cb47`, built by [`scripts/build_push.sh`](src/model-training/austin_los/scripts/build_push.sh), with outputs under `gs://ac215-furcast/models/austin_los/<model>/<wandb_run_id>/`. Part 3 is the automated pipeline: it rebuilds the data and trains with a different image (`austin-trainer-runtime:v2`, built together with the `austin-training:v2` controller by [`docker-build-push.sh`](src/model-training/austin_los/docker-build-push.sh)) and writes to a fixed output root, `$DATA_BUCKET/austin/v2/model/<model>`. Both build scripts are intended to exist; this section uses only `scripts/build_push.sh`.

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

# ① remaining LOS (production): current-only data
uv run python scripts/submit_vertex_job.py --image "$IMG" --model cox_cs \
  --config configs/cox_cs.yaml --data-uri "$CURRENT" --run-name cox_cs-v1-vertex

# ② P(adopted within 30 days) (production): combined data, legacy rows from 2020 on
uv run python scripts/submit_vertex_job.py --image "$IMG" --model lgbm \
  --config configs/lgbm.yaml --data-uri "$COMBINED" --legacy-min-year 2020 \
  --run-name lgbm-combined-v1-legacy2020-vertex

# baseline (optional)
uv run python scripts/submit_vertex_job.py --image "$IMG" --model km_baseline \
  --config configs/km_baseline.yaml --data-uri "$CURRENT" --run-name km-v1-vertex

# comparison (optional): lgbm on current-only data, same image as production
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

**[MS3 change] Austin current + legacy training data.** MS2 already versioned both current and legacy raw JSON snapshots and supported historical experiments. Its frozen `current_competing` package used current-system episodes for training and evaluation. MS3 adds a separately versioned `combined_competing/v1` package: legacy records are cleaned and aligned to the current intake-feature schema, then added **only to training**. The source data remains the frozen MS2 snapshot; this release does not replace it with a fresh upstream download.

| Preprocessing area | Milestone 2: frozen current package | Milestone 3: combined package |
|---|---|---|
| Training population | 7,398 current episodes; legacy data was not part of this current training package | 7,398 current + 159,512 legacy = **166,910 training episodes** |
| Schema and cleaning | Current-system intake features, outcome labels, split assignments and train-fitted preprocessing | Explicit legacy-to-current field/category mappings; ambiguous composite breed/color values remain `Unknown`; source records and exclusion reasons are retained for audit |
| Legacy episode construction | Historical data existed separately from the frozen current package | Match the nearest outcome for the same legacy animal strictly after intake and before its next intake; isolate unknown outcomes, conflicting records and unreliable timelines |
| Labels and censoring | Existing competing-risks labels: adoption, other exit and censoring | Preserve current labels; legacy contributes 81,445 adoptions, 76,823 other exits and 1,244 assumed administrative censors at **2025-05-05 end-of-day, America/Chicago** |
| Evaluation splits | Frozen validation: **5,755**; test: **3,440** | Preserve current validation/test membership, physical order and label CSV bytes; no legacy episodes enter validation/test. The split-boundary exclusion from 1.4 is unchanged. No additional exclusion is applied to current episodes near the legacy-to-current system migration: no verified migration marker exists, so intake date alone is not used to drop them |
| Feature fitting | Fit preprocessing on current train only; **86 encoded columns** | Fit preprocessing on combined train only; **90 encoded columns**, including four additional Unknown/Other columns. Validation/test are transformed with the new preprocessor |
| Versioning and handoff | DVC-versioned raw inputs, matrices, labels and fitted preprocessor | Separate core and provenance DVC targets; immutable GCS release with manifest/checksums; actual-loader checks on local, DVC-restored and GCS-downloaded bundles |

The 86-to-90 change is an expansion of the **encoded feature space**, not four new raw input fields. Column order also changes, so the combined matrices, `feature_names.json`, fitted preprocessor and newly trained model must be used together. Frozen evaluation **labels** remain byte-identical; evaluation **feature matrices** are regenerated in the new 90-column space.

**Published data and reproduction.** The combined package is available at:

```text
gs://ac215-furcast/processed/austin_los/combined_competing/v1/
```

Its DVC targets are `results/austin_los/combined_competing/v1.dvc` (11 core files) and `results/austin_los/combined_competing/v1_provenance.dvc` (8 provenance files), available in [PR #11](https://github.com/schen0320/AC215_FurCast/pull/11). The GCS release contains 22 objects including the frozen split-ID lists and root manifest. Publication was followed by DVC recovery from an initially empty cache, an independent full GCS download, checksum comparisons and real training-loader verification. The logs and JSON outputs of these checks are in [`docs/austin_ms3_evidence/formal-release-20261110/`](docs/austin_ms3_evidence/formal-release-20261110/) (`SHA256SUMS.txt` covers every file in that folder).

**Reproducing the combined package.** Run from the repository root after `set -a; source config/gcp.env; set +a`:

```bash
# Restore the core (11 files) and provenance (8 files) packages from DVC; the .dvc files are in PR #11
dvc pull -r austin_los \
  results/austin_los/combined_competing/v1.dvc \
  results/austin_los/combined_competing/v1_provenance.dvc

# If src/model-training/austin_los/splits/ is missing, re-export the frozen split-ID lists from the current package
python src/model-training/austin_los/scripts/export_split_ids.py \
  --data-dir results/austin_los/austin_current_competing \
  --version v1 --out src/model-training/austin_los/splits

cd src/model-training/austin_los

# Checksums: compare each published GCS file's md5 with manifest.json
uv run --locked python - <<'PY'
import json, gcsfs
from los_cox import io_utils
uri = 'gs://ac215-furcast/processed/austin_los/combined_competing/v1'
m = json.loads(gcsfs.GCSFileSystem().cat(uri + '/manifest.json'))
bad = [n for n, f in m['files'].items() if io_utils.fingerprint(f'{uri}/{n}') != f['md5']]
print(len(m['files']), 'files checked; mismatches:', bad)
PY

# Loader: read train/validation through the real training loader (test is not downloaded) and check the shapes
uv run --locked python - <<'PY'
import json
from los_cox.data import materialize_data, load_splits
directory = materialize_data('gs://ac215-furcast/processed/austin_los/combined_competing/v1/', include_test=False)
train, validation, test = load_splits(directory, include_test=False)
assert train.X.shape == (166910, 90) and validation.X.shape == (5755, 90) and test is None
assert len(json.loads((directory / 'feature_names.json').read_text())) == 90
print(directory, train.X.shape, validation.X.shape)
PY
```

**Scope and limitations.** Legacy/current animal IDs do not provide a verified cross-system identity mapping. Source prefixes prevent identifier collisions but do not establish independence of physical animals across systems. Unmatched legacy episodes are censored under the agreed administrative assumption, not confirmed in-care status; 37 retained censor intervals cross a later intake and are flagged. These limitations remain documented.

**[MS3 change] Models trained on this package.** The production `lgbm` is trained on `combined_competing/v1` with `legacy_min_year: 2020`, so it uses 63,065 of the package's 166,910 training episodes (see 1.1). The production `cox_cs` and the `km_baseline` reference stay on `current_competing/v1` (see 1.1 and 1.5). The combined package has its own 90-column preprocessor, so a model trained on it must be served with the `preprocessor.joblib` from its own model directory. 86-column and 90-column models are not interchangeable.

### 1.5 Reference runs (evidence)

All of these runs were trained on Vertex AI and tracked in W&B. The metrics are on the frozen validation split (5,755 episodes).

| Role | Model | Training data | W&B run | Vertex job ID | Image | `d0/brier_adopt_30d` ↓ | `d0/bss_adopt_30d` ↑ | `d0/auc_adopt_30d` ↑ | `d0/citl_adopt_30d` (0 = calibrated) | `d30/citl_adopt_30d` (0 = calibrated) | `rmst_calib_bias_180` (days, 0 = calibrated) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Production ①** remaining LOS | `cox_cs` | `current_competing/v1` | [cox_cs-v1-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/jdimt3hz) (`jdimt3hz`) | `7750220321868742656` | `b75cb47` | 0.194 | 0.100 | 0.695 | −0.034 | +0.053 | +5.6 |
| **Production ②** P(adopted ≤ 30 days) | `lgbm` | `combined_competing/v1`, legacy ≥ 2020 | [lgbm-combined-v1-legacy2020-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/dgc7360k) (`dgc7360k`) | `3906960989861445632` | `b75cb47` | **0.162** | **0.256** | **0.814** | −0.039 | +0.016 | — (no curves) |
| Baseline | `km_baseline` | `current_competing/v1` | [km-v1-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/y8eveyni) (`y8eveyni`) | `1985612798834507776` | `b75cb47` | 0.216 | 0 | 0.500 | −0.013 | +0.090 | +6.6 |
| Comparison | `lgbm` | `current_competing/v1` | [lgbm-v1-b75cb47-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/h2pz8nlj) (`h2pz8nlj`) | `205538657837252608` | `b75cb47` | 0.163 | 0.243 | 0.809 | −0.042 | +0.054 | — |
| Comparison | `cox_cs` | `combined_competing/v1` | [cox_cs-combined-v1-vertex](https://forge.coreweave.com/wandb/furcast215/furcast215/runs/viy10xh7) (`viy10xh7`) | `716160653869449216` | `b75cb47` | 0.194 | 0.102 | 0.688 | +0.000 | −0.022 | +9.1 |

*CITL (calibration-in-the-large) = mean predicted P(adopted within 30 days) minus the observed Aalen-Johansen adoption probability, for animals in care at the landmark ([`evaluate.py`](src/model-training/austin_los/evaluate.py)); negative = under-predicts adoption, 0 = calibrated.*

How to read the table:
- **Adoption probability (②):** `lgbm` clearly beats the baseline and `cox_cs` on Brier, BSS and AUC. Its day-0 CITL (−0.039) is further from 0 than the baseline's (−0.013): on average it predicts about 4 percentage points too low at intake. On the same image, adding legacy training data slightly improves `d0/brier_adopt_30d`, `d0/bss_adopt_30d`, `d0/auc_adopt_30d`, `d0/citl_adopt_30d` and `d30/citl_adopt_30d`, but the gains are small; see 1.1.
- **Remaining LOS (①):** `cox_cs` over-predicts the average stay by about 5.6 days, and by more (9.1 days) when trained on combined data. This is why production `cox_cs` stays on current-only data. `km_baseline`, which uses no features, has `rmst_calib_bias_180 = +6.6` days too, and its `d0/citl_adopt_30d = −0.013` (it under-predicts adoption on validation). Both fit the temporal shift, so most of the `cox_cs` bias comes from the temporal shift (shorter stays in the first half of 2026 than in the training period) rather than from the model; see "Known issue" in the [module README](src/model-training/austin_los/README.md).
- **Limitations:** for animals still in care at day 30, `cox_cs` under-predicts the remaining stay (`d30/rmst_calib_bias_180 = −8.8` days). This matters because the product re-scores animals while they wait.
- **Optimistic metrics:** validation scores of `cox_cs` and `lgbm` are somewhat optimistic, because their hyperparameters were selected on validation.

#### Evidence: training runs tracked in W&B

The screenshots below come from the two production runs (W&B model artifact alias `production`). Both were trained on Vertex AI with image `b75cb47`.

The W&B run overview pages, exported as PDF, show:
- the run state (Finished) and the tags (`vertex`, …);
- the Vertex worker hostname (`cmle-training-workerpool0-…`);
- the config and the validation summary.

[cox_cs-v1-vertex overview (PDF)](docs/evidence/ms3/austin_pipeline/wandb_cox_cs-v1-vertex_overview.pdf) ·
[lgbm-combined-v1-legacy2020-vertex overview (PDF)](docs/evidence/ms3/austin_pipeline/wandb_lgbm-combined-v1-legacy2020-vertex_overview.pdf)

**`cox_cs`: remaining LOS (①)**

![cox_cs on validation: mean predicted adoption / other-exit CIF vs Aalen-Johansen estimate](docs/evidence/ms3/austin_pipeline/cox_curves_vs_aj.png)

*`val/curves_vs_aj`: mean predicted cumulative incidence (dashed) against the observed Aalen-Johansen curves (solid), for adoption and other exits.*

| At intake (day 0) | Still in care at day 30 |
|---|---|
| ![cox_cs RMST calibration at intake](docs/evidence/ms3/austin_pipeline/cox_media_images_val_d0_rmst_calibration_180_4_481265116e6837881e0d.png) | ![cox_cs RMST calibration at day 30](docs/evidence/ms3/austin_pipeline/cox_media_images_val_d30_rmst_calibration_180_5_41b54ae8123f9549f648.png) |

*`val/d0/rmst_calibration_180` and `val/d30/rmst_calibration_180`: the predicted restricted mean (remaining) stay, grouped into deciles, against the Kaplan-Meier estimate.*
- *At intake (left) the points rise in order, so the ranking is right, but they sit below the diagonal: stays are over-predicted (`rmst_calib_bias_180 = +5.6` days).*
- *For animals still in care at day 30 (right) they sit above it: the remaining stay is under-predicted (`d30/rmst_calib_bias_180 = −8.8` days).*

**`lgbm`: P(adopted within 30 days) (②)**

| At intake (day 0) | Still in care at day 30 |
|---|---|
| ![lgbm calibration at landmark day 0](docs/evidence/ms3/austin_pipeline/lgbm_media_images_val_d0_calibration_30d_3_8554754f593fc38fbd71.png) | ![lgbm calibration at landmark day 30](docs/evidence/ms3/austin_pipeline/lgbm_media_images_val_d30_calibration_30d_4_0d82fec4961b18da7390.png) |

*`val/d0/calibration_30d` and `val/d30/calibration_30d`: predicted P(adopted in the next 30 days) against the observed adoption share, in 10 bins, for animals in care at day 0 and at day 30. At intake the points lie close to the diagonal, but the model under-predicts on average: `d0/citl_adopt_30d = −0.039`, about 4 percentage points too low.*

![lgbm feature importance (gain), top 20](docs/evidence/ms3/austin_pipeline/lgbm_media_images_model_feature_importance_gain_top20_1_d1b2ded1855c9f031238.png)

*`model/feature_importance_gain_top20`: age-related features (`age_at_landmark_days`, intake age) and `landmark_day` dominate.*

### 1.6 Multi-GPU / distributed training

**Not applicable.** All three models are CPU models on tabular data. The largest job, `cox_cs` on the 166,910-episode combined training set with 90 features, finishes in about 5 minutes on a single `n1-standard-4`, and the production runs take 2 minutes or less. Multi-GPU or distributed training would add cost and complexity without a meaningful speed-up. `--machine-type` is available if a larger machine is ever needed.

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
