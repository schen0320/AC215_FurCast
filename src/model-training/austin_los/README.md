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

## Legacy data in training: `legacy_min_year`

`combined_competing/v1` adds 159,512 legacy train episodes from 2013-10 to 2025-05 to the 7,398 current train
episodes. Validation and test are identical to v1.

`legacy_min_year` drops legacy **train** rows admitted before that year (local intake year).

- Current train rows, validation and test are never touched.
- The preprocessor in the data package is used as is, not refit.
- `null` keeps all rows and gives results identical to running without the option.
- Set it in the config, or override it per run with `--legacy-min-year 2020` (or `null`).
- W&B config and `config.yaml` record `legacy_min_year`, `train_rows_current`, `train_rows_legacy_total` and
  `train_rows_legacy_kept`.

| Model | Production setting |
|---|---|
| `cox_cs` | `legacy_min_year: null` (all legacy rows) |
| `lgbm` | `legacy_min_year: 2020` |

### How the year was chosen (temporal validation inside train; the validation split is not used)

- **Internal validation:** current train episodes admitted on or after 2025-10-01 (n = 2,173). Their outcomes are
  observed only until the train cutoff 2026-01-01.
- **Internal training:** all other train rows, with legacy filtered by the candidate year. 70 rows of animals that
  also appear in the internal validation are dropped.
- **Hyperparameters:** `cox_cs` alpha selection and `lgbm` early stopping use the internal validation only.
- **Candidates:** all (`null`), 2018, 2020, 2022, 2024.

| Internal validation | all | 2018 | 2020 | 2022 | 2024 |
|---|---|---|---|---|---|
| cox `bss_90` (unreliable, see below) | **0.163** | 0.156 | 0.156 | 0.137 | 0.158 |
| cox `ibs_adopt_0_90` (unreliable) | **0.1849** | 0.1852 | 0.1857 | 0.1886 | 0.1855 |
| cox `bss_30` | 0.065 | 0.071 | 0.074 | 0.069 | **0.081** |
| cox `d0/auc_adopt_30d` | 0.673 | 0.678 | 0.680 | 0.687 | **0.688** |
| lgbm `d0/bss_adopt_30d` | 0.171 | 0.176 | **0.182** | 0.181 | 0.176 |
| lgbm `d30/bss_adopt_30d` | **0.083** | 0.077 | 0.081 | 0.079 | 0.080 |

**Conclusion.** No year is clearly better. Following the rule fixed in advance, `cox_cs` uses `null` (best
`bss_90` / `ibs_adopt_0_90`) and `lgbm` uses 2020 (best `d0/bss_adopt_30d`). The 2022 cutoff that looked best on
validation earlier is the *worst* cox year here, so that earlier result was likely selection noise.

**Caveats.**
- `bss_90` and `ibs_adopt_0_90` are unreliable on the internal validation. Follow-up is at most 92 days, only
  3 animals are still at risk at day 90, and the IPCW floor (`G_FLOOR`) is triggered.
- The 30-day metrics lean slightly towards recent years, but the gaps are small (about 0.005 to 0.015).

Validation results for the chosen setting (reported only, nothing tuned on them): `lgbm` with legacy ≥ 2020
reaches `d0/bss_adopt_30d` 0.256 and AUC 0.814, compared with 0.248 / 0.812 using all legacy rows and
0.243 / 0.809 on current data only.

## Combined training package details

Details for `combined_competing/v1`, summarised in section 1.4.1 of the [repository README](../../../README.md#141-preprocessing-changes-from-milestone-2-to-milestone-3). MS2 already versioned both current and legacy raw JSON snapshots and supported historical experiments; its frozen `current_competing` package used current-system episodes for training and evaluation. **[MS3 change]** `combined_competing/v1` cleans legacy records, aligns them to the current intake-feature schema and adds them only to training. The source data remains the frozen MS2 snapshot; this release does not replace it with a fresh upstream download.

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

Its DVC targets are [`results/austin_los/combined_competing/v1.dvc`](../../../results/austin_los/combined_competing/v1.dvc) (11 core files) and [`results/austin_los/combined_competing/v1_provenance.dvc`](../../../results/austin_los/combined_competing/v1_provenance.dvc) (8 provenance files), both on this branch. The GCS release contains 22 objects including the frozen split-ID lists and root manifest. Publication was followed by DVC recovery from an initially empty cache, an independent full GCS download, checksum comparisons and real training-loader verification. The logs and JSON outputs of these checks are in [`docs/austin_ms3_evidence/formal-release-20261110/`](../../../docs/austin_ms3_evidence/formal-release-20261110/) (`SHA256SUMS.txt` covers every file in that folder).

**Reproducing the combined package.** Run from the repository root after `set -a; source config/gcp.env; set +a`:

```bash
# Restore the core (11 files) and provenance (8 files) packages from DVC; the .dvc files are on this branch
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

## Known issue: LOS over-predicted by about 5–6 days on validation

Every curve model over-predicts the censoring-aware restricted mean stay on validation (`rmst_calib_bias_180`):
`cox_cs` v1 by +5.6 days and `cox_cs` combined by +9.1 days. This is not caused by the legacy merge alone.
Analysis (no model change):

- **Seasonality contributes about 1–2 days.**
  - Legacy 2014–2024 shows no consistent difference between intakes in the first and second half of the year
    (second minus first half is +0.1 days on average and changes sign between years).
  - By intake month there is a seasonal shape: January to March are shortest (RMST(180) 17–19 days) and May is
    longest (about 24 days).
  - Validation covers January to June while current train covers May to December, which accounts for about
    1 day of RMST(180), or about 2 days of the 30-day RMST.
- **The main driver is a drop in LOS in the first half of 2026.**
  - Legacy RMST(180) rose steadily from 16 days (2014) to about 29 days (2023–2025), and current train
    (second half of 2025) is 29.1 days.
  - Validation (first half of 2026) is 22.6 days.
  - Even against the same calendar months in 2022–2024, the validation 30-day RMST is about 1.5 days lower.
  - This breaks the long upward trend. With current data alone it cannot be told whether the drop is a one-off
    change or the start of a new trend.
- **The month features are weak.** The model has `intake_month_sin` and `intake_month_cos`, but their coefficients
  are small. Current-only training data (May to December) contains no January to April intakes, so seasonality
  cannot be learned from it.

**Suggested next steps (not implemented):**
1. Check whether the drop persists on test (2026-07 to 2026-10) once test evaluation is allowed.
2. Give seasonality more flexibility, for example month one-hot columns or a second harmonic. This only makes
   sense when training includes January to April, as the combined data does.
3. At deployment, re-estimate the Breslow baseline on the most recent months of data (a rolling recalibration).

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
  `model.joblib`, `preprocessor.joblib`, `metrics.json`, `config.yaml` and `schema.json`.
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

Serving notes:
- **Load both files from the same directory.** The model directory contains the model and the exact preprocessor
  it was trained with. `preprocessor.joblib` is a copy of the data package's `train_fitted_preprocessor.joblib`.
- **`schema.json` records the contract:**
  - `feature_names`: the preprocessor's output columns, in order.
  - `feature_names_sha256`: SHA256 of `feature_names.json`, checked against the data manifest when it has one.
  - `preprocessor.sha256`, its `source`, and how to load it.
- **Training checks the files before shipping them.** It fails if the preprocessor's output columns differ from
  `feature_names.json`, and it checks the preprocessor's md5 against the data manifest.
- **Load with `los_cox.artifacts.load_artifact`.** The v1 preprocessor is an older pickle that refers to a
  pre-layout module name. Plain `joblib.load` fails on it; `load_artifact` maps the old name.
- **Install this package.** `model.joblib` pickles `los_cox.models.*` classes, so any service that loads it
  (for example Cloud Run) must install `los_cox`, which pulls in `los_cox_data`.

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
    **Caveat:** censored animals (16% of validation, mostly long stays) are dropped, so this metric favours models
    that predict short stays. On validation the observed-exit mean is 12.4 days while the censoring-aware
    Kaplan-Meier RMST(180) is 22.6 days. Use `rmst_calib_bias_180` to judge LOS calibration.
  - `rmst_calib_bias_180`: mean predicted RMST(180) minus the Kaplan-Meier RMST(180) of the scored split.
    It counts every animal and is negative when stays are under-predicted. The W&B plot `val/d0/rmst_calibration_180`
    shows deciles of predicted RMST against the Kaplan-Meier RMST within each decile.
  - `d30/rmst_calib_bias_180` (plot `val/d30/rmst_calibration_180`): the same for remaining stay after day 30,
    restricted to animals still in care at day 30 and using conditional survival S(t)/S(30). Curve models only.
- **Landmark `d0/`, `d30/`:** only animals still in the shelter after d days, scoring the next 30 days:
  `brier_adopt_30d`, `bss_adopt_30d`, `c_index_adopt_30d`, `citl_adopt_30d`, `auc_adopt_30d`, and `n`.
- Metrics that are undefined for a model or split are omitted rather than logged as 0.

## Served median metric definitions

Metrics of [`scripts/eval_served_median.py`](scripts/eval_served_median.py), which evaluates the median remaining stay the Cloud Run API returns (results in the [repository README](../../../README.md#served-remaining-stay-median-what-the-api-returns)).

- **`median_exceed_rate`:** the IPCW estimate (censoring Kaplan-Meier on the landmark subset, as in [`evaluate.py`](evaluate.py)) of the share of animals whose true remaining stay exceeds their predicted median, among animals with a median inside the window. Below 0.5 means the medians are too long; above 0.5 means they are too short. For the 18 day-30 animals with only a lower bound, the same rate is 0.23.
- **`c_index`:** Uno's IPCW concordance ([`eval_metrics.c_index_ipcw`](eval_metrics.py)) between the predicted median and the observed remaining any-exit stay, truncated at the API window (90 − *d* days). Lower-bound animals are ranked at their bound. Tied predictions (5% of pairs at day 0, 4% at day 30) count as half. `km_baseline` gives every animal the same median, so its C is 0.5 by construction.

## Selected `lgbm` run: rows, features and labels

**[MS3 change]** How the selected `lgbm` (W&B run `dgc7360k`, summarised in section 1.1 of the [repository README](../../../README.md#11-models)) is trained:

- **Rows:** training stacks the animals in care at landmarks *d* = 0, 14, 30, 60. The selected `lgbm` (`legacy_min_year: 2020`) is trained on **63,065 episodes** (7,398 current + 55,667 of the 159,512 legacy episodes), which give **111,990 labeled landmark rows** (*d* = 0: 62,395; 14: 25,448; 30: 16,505; 60: 7,642). Source: W&B config of run `dgc7360k` (`train_rows_current`, `train_rows_legacy_kept`, `landmark_stats.train`).
- **Features:** the dataset's preprocessed features (86 for `current_competing/v1`, 90 for `combined_competing/v1`), plus the landmark day and the age at the landmark.
- **Labels:** adoption within (*d*, *d*+30] is a positive. A competing exit, or still being in care, is a negative. Animals censored inside the window with no event are excluded.
- **Legacy data:** `legacy_min_year` drops legacy training rows admitted before that year. The selected `lgbm` uses 2020, chosen by a time-based validation inside train (see [Legacy data in training](#legacy-data-in-training-legacy_min_year)).

## Validation plots (W&B)

**[MS3 change]** Plots logged to W&B by the two selected runs (model artifact alias `production`), both trained on Vertex AI with image `b75cb47`. Metrics and run IDs are in section 1.5 of the [repository README](../../../README.md#15-reference-runs-evidence).

**`cox_cs`: remaining LOS (①)**

![cox_cs on validation: mean predicted adoption / other-exit CIF vs Aalen-Johansen estimate](../../../docs/evidence/ms3/austin_pipeline/cox_curves_vs_aj.png)

*`val/curves_vs_aj`: mean predicted cumulative incidence (dashed) against the observed Aalen-Johansen curves (solid), for adoption and other exits.*

| At intake (day 0) | Still in care at day 30 |
|---|---|
| ![cox_cs RMST calibration at intake](../../../docs/evidence/ms3/austin_pipeline/cox_media_images_val_d0_rmst_calibration_180_4_481265116e6837881e0d.png) | ![cox_cs RMST calibration at day 30](../../../docs/evidence/ms3/austin_pipeline/cox_media_images_val_d30_rmst_calibration_180_5_41b54ae8123f9549f648.png) |

*`val/d0/rmst_calibration_180` and `val/d30/rmst_calibration_180`: the predicted restricted mean (remaining) stay, grouped into deciles, against the Kaplan-Meier estimate.*
*Same pattern as the Limitations in section 1.5 of the repository README: over-predicted at intake, under-predicted at day 30.*

**`lgbm`: P(adopted within 30 days) (②)**

| At intake (day 0) | Still in care at day 30 |
|---|---|
| ![lgbm calibration at landmark day 0](../../../docs/evidence/ms3/austin_pipeline/lgbm_media_images_val_d0_calibration_30d_3_8554754f593fc38fbd71.png) | ![lgbm calibration at landmark day 30](../../../docs/evidence/ms3/austin_pipeline/lgbm_media_images_val_d30_calibration_30d_4_0d82fec4961b18da7390.png) |

*`val/d0/calibration_30d` and `val/d30/calibration_30d`: predicted P(adopted in the next 30 days) against the observed adoption share, in 10 bins, for animals in care at day 0 and at day 30. At intake the points lie close to the diagonal, but the model under-predicts on average: `d0/citl_adopt_30d = −0.039`, about 4 percentage points too low.*

![lgbm feature importance (gain), top 20](../../../docs/evidence/ms3/austin_pipeline/lgbm_media_images_model_feature_importance_gain_top20_1_d1b2ded1855c9f031238.png)

*`model/feature_importance_gain_top20`: age-related features (`age_at_landmark_days`, intake age) and `landmark_day` dominate.*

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

## MS4 training experiment

See [Austin MS4 training and testing](../../../docs/austin_ms4_training.md) for the optional IPCW
LightGBM candidate, matched baseline/validation comparison command and preprocessor audit.
Real-data results are pending; the current served models are unchanged.

## MS5 retraining and promotion evaluation

`retrain.py` trains both Austin models **from scratch** using the existing `scripts/train.py`.
No deployed checkpoint is used as initialization. Cox uses current train; LightGBM uses the
existing combined adapter in real mode, current fixtures only in simulation.

```bash
uv run --locked --project src/model-training/austin_los python -m los_cox.retrain \
  --prepared outputs/austin-task-demo/prepared --out outputs/austin-task-demo/candidate
```

Each model directory includes model/preprocessor/schema/config/validation metrics and
`fit_provenance.json`: hashed animal IDs from **both training and validation**, because early stopping
and alpha selection use validation. Source IDs do not provide a verified cross-system legacy crosswalk.
A historical model needs genuine fit provenance; do not mark an inferred membership list complete.

`promotion.py` owns matched new/incumbent scoring, overlap checks and the validation gate.
Metric guards are implemented in `promotion.py`; `configs/promotion.json` supplies comparison
tolerance, bootstrap repeats and seed. When comparing releases, the same raw evaluation animals, each model's own preprocessor,
and the same training reference are used. Historical final-test labels are never loaded by this workflow.

Both d0/d30 must pass Brier/BSS, C-index and calibration guards; at least one primary metric improves.
When an incumbent is supplied, 200 paired animal-cluster bootstrap draws compute 95% percentile intervals for IPCW Brier
improvement. The preselected d0 interval must have lower bound > 0. The d30 interval is reported;
this is not a simultaneous significance claim for all metrics or a substitute for power analysis.
No incumbent, missing/invalid metrics, overlapping animals or unsupported follow-up prevent promotion.
A missing incumbent does not prevent historical candidate training and candidate-only scoring.
Simulation can never be eligible, regardless of scores.

Training writes `candidate/<model>/local/metrics.json` (validation metrics). Release evaluation writes
run-level `metrics.json` and `gate.json`, plus `uncertainty.json` when a comparison is available.
See [workflow guide](../../ml-workflow/austin_los/README.md) for full local/GCS examples.


MS5 historical replay is explicitly separated from real promotion. See
[workflow replay instructions](../../ml-workflow/austin_los/README.md#evaluation-purposes).
Replay uses real past data, may reuse historical evaluation animals only for evaluation,
and can never authorize deployment. Training remains from scratch. When an incumbent is supplied, both releases are
scored on the same rows using their own preprocessing. Without one, candidate metrics
can still be recorded, but deployment eligibility fails closed.
