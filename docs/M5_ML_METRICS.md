# Model metrics and promotion thresholds

This page lists the metrics FurCast uses to evaluate each model and the thresholds a retrained model must meet before it can be deployed. Only the Austin adoption model is retrained automatically, so it is the only model with an automated promotion gate. Breed and Pawpularity are trained offline; their reported metrics are listed in [section 5](#5-breed-and-pawpularity).

Sources: [`promotion.py`](../src/model-training/austin_los/promotion.py) (gate), [`configs/promotion.json`](../src/model-training/austin_los/configs/promotion.json) (bootstrap settings), [`configs/ms5.json`](../src/data-processor/austin_los/configs/ms5.json) (data sufficiency), [`ms5_data.py`](../src/data-processor/austin_los/ms5_data.py) (evaluation window).

## 1. Austin metrics

The Austin service has two models. Both are scored on the same animals, at two landmarks: **d0** (all animals at intake) and **d30** (animals still in the shelter 30 days after intake). Metrics use inverse probability of censoring weights (IPCW), because some animals have no recorded outcome yet.

| Model | Predicts | Metric | Meaning | Ideal |
|---|---|---|---|---|
| Cox (`cox_cs`) | Expected remaining stay | `c_index` | How well predicted stays rank actual stays | 1 (0.5 = random) |
| Cox (`cox_cs`) | Expected remaining stay | `median_exceed_rate` | Share of animals whose actual stay exceeds the predicted median | 0.5 |
| LightGBM (`lgbm`) | Probability of adoption within 30 days | `brier_adopt_30d` | Mean squared error of that probability | 0 |
| LightGBM (`lgbm`) | Probability of adoption within 30 days | `bss_adopt_30d` | Brier skill score against a baseline with no animal features | 1 (0 = no better than baseline) |
| LightGBM (`lgbm`) | Probability of adoption within 30 days | `citl_adopt_30d` | Calibration in the large: mean predicted probability minus observed adoption rate | 0 |

The evaluation also records `auc_adopt_30d` and `c_index_adopt_30d` for LightGBM. These are reported but not part of the gate.

## 2. Promotion thresholds

A retrained model (the **candidate**) is compared with the deployed model (the **incumbent**) on the same evaluation animals. It is eligible for deployment only if **every** check below passes. A small tolerance of `1e-10` absorbs floating-point noise.

| # | Model | Metric (checked at d0 and d30) | Pass condition |
|---|---|---|---|
| 1 | Cox | `c_index` | 0.5 < candidate ≤ 1, and candidate ≥ incumbent |
| 2 | Cox | `median_exceed_rate` | 0 ≤ candidate ≤ 1, and \|candidate − 0.5\| ≤ \|incumbent − 0.5\| |
| 3 | LightGBM | `brier_adopt_30d` | candidate ≥ 0, and candidate ≤ incumbent |
| 4 | LightGBM | `bss_adopt_30d` | 0 < candidate ≤ 1 |
| 5 | LightGBM | `citl_adopt_30d` | −1 ≤ candidate ≤ 1, and \|candidate\| ≤ \|incumbent\| |
| 6 | Both | Improvement | At least one of `c_index` (higher) or `brier_adopt_30d` (lower) strictly improves at d0 or d30 |
| 7 | LightGBM | Uncertainty | Paired bootstrap over animals, 200 repeats, seed 42: the lower bound of the 95% interval for the d0 Brier improvement must be > 0. The d30 interval is recorded for review only. |

In short, the candidate must not get worse on any metric, must get better on at least one primary metric, and its d0 Brier improvement must hold up under resampling.

A run is also rejected, whatever its metrics, if:

- any metric is missing or not a finite number;
- there is no verified incumbent (model files, preprocessor, schema and fit provenance must match their recorded SHA-256);
- any evaluation animal was used to fit either model;
- the candidate fails the serving compatibility smoke test;
- the run is simulated (fictional fixture data) or a historical replay.

## 3. Data sufficiency rules

Before training, the workflow checks that there is enough independent, mature data to evaluate a candidate fairly. If not, the run stops with status `blocked` and the deployed model stays in place.

| Rule | Value | Why |
|---|---|---|
| Evaluation cohort | One calendar month of intakes | A fixed, frozen cohort; it cannot change by rerunning later |
| Earliest evaluation month | Must start on or after 2026-10-12 | Animals before this date may have been seen by the current model |
| Follow-up | 90 days after the cohort month ends | Outcomes must be observable before scoring |
| Validation window | 120 days before the cohort month | Used for model selection, not for the gate |
| Minimum rows per split | 30, with both adoption and other outcomes present | Avoid scoring on a tiny sample |
| Minimum rows per landmark | 20 animals at risk | Same, for d0 and d30 |
| Minimum adoptions per landmark | 5 within 30 days | The 30-day adoption metrics need events |

The first month that satisfies these rules is November 2026, which becomes evaluable on **2027-03-01**. Until then, real `promotion` runs end with `blocked` and the reason `insufficient_evaluation_support: no mature independent promotion window`. This is intended: the workflow will not promote a model it cannot evaluate on unseen, fully observed animals. Each cohort is marked as used before scoring, so a rejected candidate cannot be retried on the same animals.

To demonstrate the full pipeline before then, run the workflow with `evaluation_purpose: historical-replay`. It trains and scores on past real data but can never deploy.

## 4. Real-data results: historical replay (2026-12-08)

Run `20261208T215703Z-53304dba`, real Austin Animal Center data. Both models were retrained from scratch and compared with the historical production models (DVC Cox M1 and LightGBM `dgc7360k`, artifact hashes verified against release commit `d207fc7`). Full record: [historical-replay-verification.json](evidence/ms5/austin/historical-replay-verification.json).

| Split | Intake window | Observed until | Animals |
|---|---|---|---:|
| Train | before 2026-04-03 | 2026-04-03 | 9,742 (+55,667 legacy rows for LightGBM) |
| Validation | 2026-04-03 to 2026-08-01 | 2026-08-01 | 3,562 |
| Evaluation | August 2026 | 2026-11-30 | 1,025 at d0, 192 at d30 |

No evaluation animal appears in either model's training or validation data.

| Model | Metric | Candidate | Incumbent | Check |
|---|---|---:|---:|---|
| Cox | d0 `c_index` | 0.652 | 0.596 | pass (improved) |
| Cox | d30 `c_index` | 0.584 | 0.516 | pass (improved) |
| Cox | d0 `median_exceed_rate` | 0.290 | 0.322 | **fail** (further from 0.5) |
| Cox | d30 `median_exceed_rate` | 0.538 | 0.626 | pass |
| LightGBM | d0 `brier_adopt_30d` | 0.1733 | 0.1769 | pass (improved) |
| LightGBM | d30 `brier_adopt_30d` | 0.2336 | 0.2304 | **fail** (worse) |
| LightGBM | d0 `bss_adopt_30d` | 0.285 | 0.270 | pass |
| LightGBM | d30 `bss_adopt_30d` | 0.036 | 0.050 | pass (above 0) |
| LightGBM | d0 `citl_adopt_30d` | −0.092 | −0.077 | **fail** (worse calibration) |
| LightGBM | d30 `citl_adopt_30d` | 0.018 | 0.084 | pass |
| LightGBM | d0 `auc_adopt_30d` (reported only) | 0.833 | 0.815 | — |
| LightGBM | d30 `auc_adopt_30d` (reported only) | 0.630 | 0.627 | — |

Bootstrap, d0 Brier improvement (incumbent − candidate): 95% interval [0.00045, 0.00621], lower bound > 0, **pass**. The d30 interval [−0.0261, 0.0126] includes zero and is recorded for review only.

**Outcome: rejected.** The candidate ranks animals better and has a lower d0 Brier score, but three checks regressed. A historical replay is never eligible for deployment in any case. This run shows the gate rejecting a candidate that improves some metrics while regressing on others.

Two related checks behaved as designed: rerunning with unchanged inputs returned `skipped_no_meaningful_change`, and a real `promotion` run returned `blocked` before training (section 3).

## 5. Breed and Pawpularity

These models are trained offline and are not retrained by CI/CD. They have no automated promotion gate. A release is deployed only if every model file matches the SHA-256 listed in [`config/gke-model-release.json`](../config/gke-model-release.json). This check confirms the files are intact; it does not measure accuracy.

| Model | Metric | Result | Evaluated on | Source |
|---|---|---:|---|---|
| Breed | Top-1 accuracy | 93.84% | Oxford-IIIT Pet held-out test set, 3,669 images, 37 breeds | [model report](breed_identification_model_report.md) |
| Breed | Top-3 accuracy | 99.32% | same | same |
| Breed | Macro F1 | 0.938 | same | same |
| Breed | Top-1 / Top-3 accuracy | 88.37% / 97.67% | 86 external photos | same |
| Pawpularity | RMSE (primary) | 19.15 (baseline 21.32, −10.2%) | PetFinder validation split | [handoff](pawpularity_handoff.md) |
| Pawpularity | MAE | 14.07 (baseline 15.93) | same | same |
| Pawpularity | Spearman correlation | 0.395 | same | same |

The Pawpularity figures are validation results after model selection, not a final test score.
