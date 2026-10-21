# PetFinder Slow-Adoption Risk: Early Experiments

Run (UTC): 20261021T035907023998Z. Component: 0.1.0.
Snapshot: `318c68365c25ef7d6000e4f0ae2d9fe0f3ce387688b71d72dc7a4232ed19fdfd`. Seed: 215.

## Task and input
Predict P(AdoptionSpeed in {3,4}), not exact days until adoption.
Use 11 allowed fields encoded into 290 columns.
Fit on 6,931 training rows; select on 2,311 validation rows.
Preserve the source split: 5-fold StratifiedGroupKFold, seed 215; fold 0 test, 1 validation, 2..4 train; rescuer + image/text connected components before filtering.
This component reads prepared files only. No collection, preprocessing, re-splitting, or resampling is performed.
Test files are checksummed and test identity metadata is checked for overlap; test targets are not scored.

## Design rationale
A prior-only classifier is the no-feature reference. Logistic regression directly accepts the sparse matrices.
The C sweep [0.1, 1.0, 10.0] compares regularization strengths; smaller C means stronger regularization.
No class weighting: the training slow rate is 48.69%.
Select maximum validation AP, using candidate order to break ties. AP means Average Precision, not trapezoidal PR-AUC.
Select a separate flag threshold by maximum validation F1, breaking ties toward the highest threshold.
Top-10% and top-20% ranking evaluate review capacity independently of the flag threshold.
Equal scores use seeded random tie-breaking; dummy top-K scores do not establish ranking ability.

## Validation results (F1 uses threshold 0.5)
| Model | AP | ROC-AUC | Brier | P@20% | R@20% | F1@0.5 | Fit seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| dummy_prior | 0.4868 | 0.5000 | 0.2498 | 0.4428 | 0.1822 | 0.0000 | 0.001 |
| logistic_C0.1 | 0.6169 | 0.6312 | 0.2363 | 0.6847 | 0.2818 | 0.5546 | 0.064 |
| logistic_C1 | 0.6100 | 0.6235 | 0.2382 | 0.6717 | 0.2764 | 0.5572 | 0.221 |
| logistic_C10 | 0.5949 | 0.6163 | 0.2426 | 0.6587 | 0.2711 | 0.5563 | 0.512 |

## Decision and interpretation
Select **logistic_C0.1**. AP gain over prior: +0.1301.
Brier change versus prior: -0.0135 (negative is better).
At top 20%, review 463 profiles and find 317 of 1125 slow profiles.
The tuned threshold 0.323809 gives validation F1 0.6608 and flags 2083 profiles (90.1%).
Always predicting slow gives F1 0.6548. A maximum-F1 threshold does not enforce a review budget.
Model and threshold selection reuse validation data; these development scores are not unbiased final test estimates.

## Next technical decisions
1. Keep the same cohort, splits, and feature policy when comparing CatBoost on original categorical fields.
2. If probability accuracy is inadequate, evaluate calibration with group-isolated training folds before final test evaluation.
3. Consider text or image features only after checking availability at prediction time and leakage, on comparable cohorts.
4. Freeze model choices and the operational review rule, then evaluate the reserved internal test once.
5. Later move the same versioned input contract to GCS and orchestrate containers in Vertex AI Pipelines.

## Limits
The curated cohort consists of single-pet listings. Group validation is not temporal validation or proof of future shelter performance.
Field/photo timestamps remain unverified. Association with slow adoption does not prove intervention effectiveness.
Probability scores have not undergone a separate calibration experiment.
The model artifact expects the same prepared feature matrix, not raw profiles. Serving also needs the matching training-fitted preprocessor.
Source audit.json records the prior preprocessing run; this separate report records model training.

## Final test
Not evaluated. No test-based tuning.
