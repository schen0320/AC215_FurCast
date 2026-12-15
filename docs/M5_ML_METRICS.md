# Model metrics and promotion thresholds

This page lists the metrics FurCast uses to evaluate each model and the thresholds a retrained model must meet before it can be deployed. Only the Austin adoption model is retrained automatically, so it is the only model with an automated promotion gate. Breed and Pawpularity are trained offline; their reported metrics are listed in [section 5](#5-breed-and-pawpularity).

Sources: [`promotion.py`](../src/model-training/austin_los/promotion.py) (gate), [`configs/promotion.json`](../src/model-training/austin_los/configs/promotion.json) (bootstrap settings), [`configs/ms5.json`](../src/data-processor/austin_los/configs/ms5.json) (data sufficiency), [`ms5_data.py`](../src/data-processor/austin_los/ms5_data.py) (evaluation window).

## 1. Austin metrics

The Austin service has two models. Both are scored on the same animals, at two landmarks: **d0** (all animals at intake) and **d30** (animals still in the shelter 30 days after intake). Metrics use inverse probability of censoring weights (IPCW), because some animals have no recorded outcome yet.

| Model | Predicts | Metric | Meaning | Ideal |
|---|---|---|---|---|
| Cox (`cox_cs`) | Median remaining time to any exit | `c_index` | How well predicted stays rank actual stays | 1 (0.5 = random) |
| Cox (`cox_cs`) | Median remaining time to any exit | `median_exceed_rate` | Share of animals whose actual stay exceeds the predicted median | 0.5 |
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

The candidate must pass every absolute and comparative guard, improve at least one primary metric, and have a positive d0 Brier improvement interval. BSS must exceed zero; it is not compared against incumbent BSS. Checks are implemented in `promotion.py`; `configs/promotion.json` supplies tolerance, bootstrap repeats and seed.

A run is also rejected, whatever its metrics, if:

- any metric is missing or not a finite number;
- there is no verified incumbent (model files, preprocessor, schema and fit provenance must match their recorded SHA-256);
- any evaluation animal was used to fit either model;
- the candidate fails the serving compatibility smoke test;
- the run is simulated (fictional fixture data) or a historical replay.

## 3. Data sufficiency rules

Strict `promotion` checks for sufficient independent, mature evaluation data before training. If support is missing, it stops with `blocked`. The main default, `historical-replay`, can train on historical data now, but cannot authorize deployment. Both purposes enforce sample and event support checks.

| Rule | Value | Why |
|---|---|---|
| Evaluation cohort | One calendar month of intakes | A fixed, frozen cohort; it cannot change by rerunning later |
| Earliest evaluation month | Must start on or after 2026-10-12 | Boundary after the historical final-test snapshot; animal membership is checked separately |
| Follow-up | 90 days after the cohort month ends | Outcomes must be observable before scoring |
| Validation window | 120 days before the cohort month | Used for model selection, not for the gate |
| Minimum rows per split | 30, with both adoption and other outcomes present | Avoid scoring on a tiny sample |
| Minimum rows per landmark | 20 animals at risk | Same, for d0 and d30 |
| Minimum adoptions per landmark | 5 within 30 days | The 30-day adoption metrics need events |

The first month that satisfies these rules is November 2026, which becomes evaluable on **2027-03-01**. Until then, real `promotion` runs end with `blocked` and the reason `insufficient_evaluation_support: no mature independent promotion window`. This is intended: the workflow will not promote a model it cannot evaluate on independent animals with sufficient follow-up (censored observations can remain). Each cohort is marked as used before scoring, so a rejected candidate cannot be retried on the same animals.

To demonstrate the full pipeline before then, run the workflow with `evaluation_purpose: historical-replay`. It trains and scores on past real data but can never deploy.

## 4. Main real-data results: historical replay (2026-12-13)

[Main Actions run 49156589301](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589301), commit `9e38bd6b26bf1fa3adadcdf7ea8900e3260cfc13`, completed real-data training and evaluation. Internal run ID: `20261213T195859Z-cd4c0a4f`. Both models were fitted from scratch. The report has `incumbent: null`, so these scores do not demonstrate improvement over the deployed models.

| Split | Intake window (end exclusive) | Outcome cutoff | Current episodes |
|---|---|---|---:|
| Train | Before 2026-04-03 | 2026-04-03 | 9,742 |
| Validation | 2026-04-03 to 2026-08-01 | 2026-08-01 | 3,562 |
| Historical evaluation | 2026-08-01 to 2026-09-01 | 2026-11-30 | 1,025; 192 remain at risk at d30 |

LightGBM additionally uses the legacy training adapter. Current splits are isolated by animal. Historical final-test animals are excluded from fitting but may appear in replay evaluation; this is not independent promotion evidence.

| Model | Metric | d0 candidate | d30 candidate |
|---|---|---:|---:|
| Cox | `c_index` | 0.6521 | 0.5825 |
| Cox | `median_exceed_rate` | 0.2896 | 0.5417 |
| LightGBM | `brier_adopt_30d` | 0.1737 | 0.2314 |
| LightGBM | `bss_adopt_30d` | 0.2833 | 0.0455 |
| LightGBM | `citl_adopt_30d` | -0.0898 | 0.0213 |
| LightGBM | `auc_adopt_30d` (reported only) | 0.8324 | 0.6328 |

**Outcome: historical replay completed; deployment ineligible.** Replay purpose and the missing verified incumbent prevent promotion. Missing comparison checks are not evidence of measured regression. No paired-bootstrap comparison was produced by this run.

[Repeated main run 49157067151](https://github.com/schen0320/AC215_FurCast/actions/runs/49157067151) returned `skipped_no_meaningful_change`. See the [main evidence index](evidence/ms5/austin/README.md) for artifact locations, retention and storage limitations.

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
