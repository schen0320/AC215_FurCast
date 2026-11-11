> Current v2 container commands: [run guide](../../../docs/AUSTIN_GCP_PIPELINE_ZH.md).
> `Dockerfile` is now the controller; `Dockerfile.runtime` executes uploaded source packages.
> Historical direct-image examples below describe the previously published trainer images.

# Austin LOS training (`los_cox`)

Competing-risks length-of-stay models for Austin Animal Center (event 1 = adoption, 2 = other exit, 0 = censored),
trained on Vertex AI with experiment tracking in Weights & Biases.

| Registry key | Model | Notes |
|---|---|---|
| `km_baseline` | Population-average Aalen-Johansen curves from train (competing-risks analogue of KM) | No inputs; reference for BSS |
| `cox_cs` | Cause-specific Coxnet (M1, `l1_ratio=0.1`) | Alpha is selected on **validation** (`alpha_selection="val"`, W&B tag `alpha_on_val`) |
| `lgbm` | LightGBM landmark supermodel for P(adopted in (d, d+30] \| in care at day d) | Target 2 only (expected LOS stays with `cox_cs`); early stopping on **validation** (tag `hparams_on_val`) |

### lgbm landmark model

- Training rows are stacked over landmarks d ∈ {0, 14, 30, 60} (`configs/lgbm.yaml`). Only animals still in
  care at day d are used.
- Features are the 86 preprocessed features plus `landmark_day` and `age_at_landmark_days`.
- Labels (`landmark.py`):
  - **1**: adopted in (d, d+30].
  - **0**: a competing exit in that window, or still in care at d+30.
  - **excluded**: censored in the window with no event.
- **Known bias:** dropping window-censored rows can bias the training labels. A later version should replace the
  exclusion with IPCW weights. The evaluation already uses IPCW on all at-risk animals, so the `d0/` and `d30/`
  metrics compare every model on the same sample and the same labels.
- No class weighting, so the predicted probabilities stay calibrated.
- lgbm has no curves, so curve-based metrics (`brier_60/90`, `ibs_adopt_0_90`, `rmst_mae_180`, `c_index`, ...)
  are not logged for it. Compare models on the shared `d0/` and `d30/` keys.
- Local macOS runs need `brew install libomp`. The image already installs `libgomp1`.

To add a model, register it in `models/__init__.py` (`MODEL_REGISTRY`) and add `configs/<key>.yaml`.
The training entry point and the Vertex submitter take any registry key, so neither needs changes.

## Prerequisites

```bash
# Shared, secret-free settings: PROJECT_ID, REGION, DATA_BUCKET, AR_REPO, SERVICE_ACCOUNT, WANDB_*
set -a; source config/gcp.env; set +a            # from the repo root

gcloud auth login
gcloud auth application-default login            # ADC for GCS, Secret Manager, Vertex
gcloud auth configure-docker us-central1-docker.pkg.dev   # push to Artifact Registry

cd src/model-training/austin_los && uv sync      # dev env (includes google-cloud-aiplatform, dvc, pytest)
```

The W&B API key is never stored in the repo or the image. The training code uses `WANDB_API_KEY` if it is set.
Otherwise it reads `projects/$PROJECT_ID/secrets/$WANDB_SECRET_NAME/versions/latest` from Secret Manager, using ADC
locally or the `furcast-ml` service account on Vertex.

## Data versions

```
DVC (results/austin_los/austin_current_competing.dvc, remote gs://ac215-furcast/austin-los, content-addressed)
  └─ scripts/publish_processed.sh <VERSION>
       └─ gs://ac215-furcast/processed/austin_los/current_competing/<VERSION>/   (immutable snapshot)
            ├─ X_{train,validation,test}.npz, labels_{train,validation,test}.csv, intake_features.csv, ...
            └─ manifest.json  {data_version, git_commit, dvc_md5, per-file md5 + size}
                 └─ --data-uri for training
```

- `publish_processed.sh` runs `dvc pull`, requires a clean `dvc status`, and **refuses to overwrite** an existing version.
- Training checks every file it reads against `manifest.json`. It logs `data_version`, `data_md5` (the DVC md5),
  and the manifest to the W&B config.
- The split is temporal and fixed upstream (train before 2026-01-01, validation before 2026-07-01, test after that).
  Test files (`X_test.npz`, `labels_test.csv`, `labels_and_splits.csv`) are **not downloaded or opened** unless
  `--eval-test` is passed.

Current version: `v1` = DVC md5 `56c23527573b6ccb47d1503dbf5ebf6e.dir`.

### Data split (fixed dates, not proportions)

The split is made upstream by `competing_split` with the fixed boundaries `CURRENT_CUTOFFS` in
`src/data-processor/austin_los/furcast_data.py`. No ratio or seed is involved.

| Split | Intake (prediction) time | Outcomes observed up to (censoring date) | Episodes |
|---|---|---|---|
| train | before 2026-01-01 | 2026-01-01 00:00 (America/Chicago) | 7,398 |
| validation | 2026-01-01 to 2026-07-01 | 2026-07-01 00:00 | 5,755 |
| test | 2026-07-01 to the snapshot | 2026-10-11 19:00 (data snapshot) | 3,440 |

- **Animal-disjoint.** An animal whose episodes fall into more than one period is excluded entirely
  (`animal_crosses_time_boundary`, 460 episodes). Train, validation and test share no `animal_id` and no
  `episode_id`; `load_splits` asserts this for every split it loads. Repeat admissions of the same animal within
  one split remain (train 223, validation 149, test 88 extra episodes).
- **Per-split censoring.** Each split only sees outcomes up to its own cutoff. An outcome after the cutoff makes
  the row censored (`event_type = 0`); the row is not dropped.
- **Why validation is more censored.** Validation intakes run right up to their cutoff, so many animals are still
  in care on 2026-07-01: 16.3% of validation episodes are censored vs 7.6% in train. This is also why more
  validation rows are excluded from the landmark labels (590 vs 224 at d=0). Test is not inspected.
- **Frozen IDs.** `splits/val_ids_v1.csv` and `splits/test_ids_v1.csv` (episode_id only) are versioned in git.
  Their md5s are logged to W&B as `split_ids_md5`, and training checks that the loaded validation episodes match
  `val_ids_v1.csv` exactly. The v1 GCS manifest is left unchanged; newer versions record them in `split_ids`.
- **Do not move the cutoffs.** Changing `CURRENT_CUTOFFS`, for example when merging legacy data, puts different
  animals into validation and test. Results would no longer be comparable, so a change requires a new data
  version and must be marked in W&B.
- **Limitation: no cross-system identity.** Animal IDs from the legacy and current shelter systems cannot be
  matched. An animal seen in both systems cannot be recognised as the same animal, so animal-level disjointness
  is only guaranteed within the current system's data.

## Reproduce training on Vertex AI

From `src/model-training/austin_los`, after sourcing `config/gcp.env`:

```bash
IMG=$(bash scripts/build_push.sh)    # builds linux/amd64, tags with the git short sha, pushes to AR, prints the URI
uv run python scripts/submit_vertex_job.py --image $IMG --model cox_cs --config configs/cox_cs.yaml \
  --data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1 --run-name cox_cs-v1-vertex
```

- `build_push.sh` warns if the working tree has uncommitted changes, because the image tag would then not match its code.
- The job runs on one `n1-standard-4` (`--machine-type` changes this) as `$SERVICE_ACCOUNT`.
  The container receives only `PROJECT_ID`, `WANDB_ENTITY`, `WANDB_PROJECT` and `WANDB_SECRET_NAME`.
- Outputs go to `gs://ac215-furcast/models/austin_los/<model>/<wandb_run_id>/` and contain
  `model.joblib`, `metrics.json`, `config.yaml` and `schema.json`.
  The same directory is also logged as a W&B `model` artifact (`austin_los-<model>`).

Other ways to run the same entry point:

```bash
# Local, fully offline (local data and output, W&B disabled, no network calls)
uv run los-cox-train --model cox_cs --config configs/cox_cs.yaml \
  --data-uri results/austin_los/austin_current_competing --output-uri /tmp/out --no-wandb

# Local container (from the repo root), with the same image as Vertex
docker build --platform linux/amd64 -f src/model-training/austin_los/Dockerfile \
  --build-arg GIT_SHA=$(git rev-parse HEAD) -t austin-los-train .
docker run --rm -v ~/.config/gcloud:/tmp/.config/gcloud:ro \
  -e GOOGLE_APPLICATION_CREDENTIALS=/tmp/.config/gcloud/application_default_credentials.json \
  --env-file config/gcp.env austin-los-train --model cox_cs --config configs/cox_cs.yaml \
  --data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1 \
  --output-uri gs://ac215-furcast/models/austin_los --run-name cox_cs-v1-docker
```

Serving note: `model.joblib` pickles `los_cox.models.*` classes, so any service that loads it (for example Cloud Run)
must install this package (`los_cox`, which pulls in `los_cox_data`).

## How reproducibility is guaranteed

| What | Where it is recorded |
|---|---|
| Code | Image tag = git short sha; `GIT_SHA` is baked into the image and logged as `git_sha` |
| Data | Immutable GCS snapshot plus `manifest.json`; W&B config has `data_uri`, `data_version`, `data_md5`, `data_manifest` |
| Model and hyperparameters | W&B config has `model`, `seed`, `params` (each hyperparameter also at top level), `eval`; for `cox_cs` also `alpha_grid` and `alpha_selected`, plus a table of the validation score for each alpha |
| Compute | `vertex_job_id` (from `CLOUD_ML_JOB_ID`; absent for local runs) |
| Environment | `uv.lock` installed with `uv sync --locked --no-dev` inside the image |

Re-running the same image on the same data version gives identical validation metrics. The local, docker and
Vertex runs of `cox_cs` agree exactly, and they also match the MS2 `product_v1` M1 results.

## Metrics (W&B keys `val/...`, `test/...` only with `--eval-test`)

- **From intake (unconditional):**
  - `brier_{30,60,90}` and `bss_{30,60,90}`: IPCW Brier score of the adoption CIF, and its skill vs the train
    Aalen-Johansen reference.
  - `ibs_adopt_0_90`: Brier integrated over days 0–90.
  - `c_index` and `c_index_robust`: IPCW C-index of CIF_adopt(90).
  - `citl_90`: calibration-in-the-large at day 90.
  - `auc_at_30d`: IPCW AUC of CIF_adopt(30); competing exits count as non-cases.
  - `rmst_mae_180`: MAE of the restricted mean stay (180 days) on animals with an observed exit.
- **Landmark `d0/`, `d30/`:** only animals still in the shelter after d days, scoring the next 30 days:
  `brier_adopt_30d`, `bss_adopt_30d`, `c_index_adopt_30d`, `citl_adopt_30d`, `auc_adopt_30d`, and `n`.
- Metrics that are undefined for a model or split are omitted rather than logged as 0.

## Multi-GPU / distributed training

Not applicable. Cox and KM are small CPU models: `cox_cs` trains in about 15 s on 7.4k rows × 86 features, and a
single `n1-standard-4` finishes the whole job in a few minutes. Most of that time is container start-up.
Distributed training or GPUs would add cost and complexity with no speed-up.

## Evidence

Screenshots are in `docs/evidence/ms3/austin_los/`:
- `wandb_run.png`: W&B run page for `cox_cs-v1-vertex` (config with `vertex_job_id`, `git_sha`, `data_manifest`; validation metrics)
- `vertex_job_succeeded.png`: Vertex AI → Training → Custom jobs showing the job as Succeeded

## Tests

```bash
uv run pytest tests/test_train_smoke.py tests/test_data_splits.py
```

- `test_train_smoke.py` trains on synthetic data offline. It blocks sockets and asserts that no test file is opened.
- `test_data_splits.py` checks that the new loader reproduces the historical split exactly.



## Current v2 controller

```bash
sh docker-shell.sh
python cli.py --package             # source tar.gz → GCS
python cli.py --train --model cox_cs # package current source, then submit training
```

`sh docker-build-push.sh` manually publishes the controller and runtime v2 images.
Local shells never publish images automatically. The runtime downloads the source
package and runs `trainer.task`; flat model output includes the paired
`preprocessor.joblib` and schema hashes from the latest handoff implementation.
Scientific code was synchronized from `milestone3-gcpsetup` at `3d2e521`.
