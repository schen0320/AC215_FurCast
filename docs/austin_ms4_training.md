# Austin MS4 training and testing

This change adds an experimental LightGBM training option and corrects a calibration plot.
It does not replace a served model. Real Austin training and validation results are **pending**.

## What changed

- The existing LightGBM baseline drops animals censored before the prediction window closes. Its
  unweighted complete-case loss can differ from the population targeted by the IPCW evaluation.
  `params.censoring_weighting: ipcw` now weights the observed training labels and validation
  early-stopping loss. The default remains `none` so existing runs can be reproduced.
- Each landmark uses its own at-risk set and shifted clock. Adoption and other exits use
  `1 / G(T-)`; animals observed beyond the horizon use `1 / G(h)`. Window-censored labels receive
  zero weight. Train and validation estimate their censoring distributions separately; validation
  outcomes do not enter training-weight estimation.
- We reuse the evaluation convention for tied exits/censoring and `G >= 0.05`. Per-landmark
  diagnostics record floor activation, maximum/total weight and Kish effective sample size.
  These weights assume the pooled censoring model is adequate within each landmark/split. They
  cannot resolve source-dependent censoring, cross-system identity uncertainty or migration errors.
- Landmark calibration plots now retain all at-risk animals and use Aalen–Johansen adoption
  incidence per bin. The previous complete-case fraction could disagree with the reported CITL.
  Small bins and unsupported horizons are marked. Calibration tables are saved with model outputs,
  including when W&B is disabled.
- A read-only preprocessor audit distinguishes `null`, `__MISSING__`, literal `Unknown` and
  unseen categories. It checks actual local artifacts, optional schema hashes/feature order and
  validation matrix parity. It does not change the serving policy.

## Validation completed here

2026-11-29, source based on `milestone3` commit `a85b27fc2c1cdcc5460e7e2a1e4a33e73cedab94`.
Runtime dependencies were installed using the existing locked environment (Python 3.12,
LightGBM 4.7.0, scikit-learn 1.9.1). Training test suite: **154 passed, 5 skipped**.
The five real-data tests require matrices not present in this environment. The observed Cox
degenerate-cause warnings arise from its synthetic smoke data and are not real model findings.

New checks cover manually computed IPCW weights, censoring/time boundaries, no-censoring
equivalence to the baseline, train/validation separation, real LightGBM fitting and serialization,
AJ calibration, preprocessor behavior, and a complete two-model offline comparison. The comparison
test verifies that test labels, test matrices and the master labels file are never opened.
These are software/fixture checks, **not measured gains on Austin data**.

The published bundle and served binary preprocessors were not available here. Anonymous GCS
access to the bundle returned HTTP 403; this environment has no Google Application Default
Credentials. GitHub access does not grant GCS access. Existing data and deployed models are intact.

## Run the real comparison

Use the existing authenticated project environment. From the repository root:

```bash
PYTHONPATH="$PWD/src" uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.compare_ipcw \
  --data-uri gs://ac215-furcast/processed/austin_los/combined_competing/v1/ \
  --output-dir results/austin_los/ms4_ipcw_comparison_01
```

If the versioned bundle is already restored locally, replace `--data-uri` with
`results/austin_los/combined_competing/v1`. Use a new output directory for each experiment;
the runner refuses to overwrite an existing directory. Add `--wandb` only when the existing
W&B environment is configured. The default writes local results without W&B calls.

Both runs use the same data download, `legacy_min_year: 2020`, seed 42, hyperparameters and
frozen validation. The sole difference is `censoring_weighting`. No test option is exposed by
this runner. It checks data fingerprints before/after and reloads each saved model for validation
prediction checks. It preserves the model/preprocessor pairing and encoded feature order.

Outputs include:

- `experiment_plan.json`, written before fitting with the data fingerprints and comparison rule.
- `baseline/lgbm/<run_id>/` and `ipcw/lgbm/<run_id>/`, each containing model, preprocessor,
  metrics, config, schema and calibration tables (`run_id` is `local` without W&B).
- `comparison.json` and `comparison.md`, with side-by-side validation metrics.

The pre-specified primary measure is the mean IPCW Brier score at d=0 and d=30, horizon=30
(lower is better). Also inspect AUC, BSS, signed CITL, calibration tables and weight diagnostics.
Validation is used for early stopping, so these are selection results. Small changes do not
establish significance. No candidate is automatically selected, uploaded or deployed. Keep the
baseline if the candidate is unsupported or worse; never choose using held-out test results.

After selecting and freezing a configuration, assess held-out test separately once under the
team's evaluation plan. Do not tune further using that test score. Cox LOS remains a separate
baseline; improving adoption probability does not establish improved length-of-stay accuracy.

## Check the preprocessing contract

On a restored combined bundle:

```bash
PYTHONPATH="$PWD/src" uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.audit_preprocessor \
  --preprocessor results/austin_los/combined_competing/v1/train_fitted_preprocessor.joblib \
  --data-dir results/austin_los/combined_competing/v1 \
  --feature-names results/austin_los/combined_competing/v1/feature_names.json \
  --output /tmp/austin-combined-preprocessor-audit.json
```

Repeat with the paired current-only bundle for Cox. To inspect a *served* preprocessor, use its
own `preprocessor.joblib` and `schema.json` with `--schema`, plus a raw intake JSON object via
`--input-json`. This object must contain the eight raw fields directly, not an API request envelope.
Use trusted project joblib files only.

The source configuration uses modal imputation and `OneHotEncoder(handle_unknown='ignore')`.
The tests confirm that null and a learned missing marker can encode differently; an unseen
category encodes as all zeros, while a rare category observed in training can have an infrequent
bucket. Actual deployed settings still need the artifact audit. Do not infer them from 86/90-column
dimensions, and do not replace all missing current values with `Unknown`: legacy breed/color
were deliberately mapped to that literal. This audit supplies evidence for frontend contract T8/T14.

## Reproduce the tests

From the repository root, using the development dependencies:

```bash
PYTHONPATH="$PWD/src" uv run --locked --project src/model-training/austin_los \
  python -m pytest src/model-training/austin_los/tests -q
```

Existing legacy identity ambiguity and administrative-censoring assumptions remain documented
limitations. This change neither proves the absence of cross-system animal overlap nor changes
the frozen validation/test membership, order or labels.
