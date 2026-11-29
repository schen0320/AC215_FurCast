# Austin MS4 training and validation results

**Decision: retain the LightGBM baseline; retain recent-baseline Cox recalibration as an
offline candidate only.** Both real-data experiments finished on 2026-11-29. Final test
matrices/labels were not read or scored; no served model, production pointer or data version
was changed. These are validation findings, not evidence of a significant generalization gain.

Branch: `codex/ms3-austin-merged-competing-v1`. LightGBM ran at
`ed9264b36219f02640ce608e928dc737e506f064`; temporal Cox ran at
`9084779016ed25416ad85f85bb75a634703e6ce6`.
[Evidence index and run records](evidence/ms4/austin_training/README.md) ·
[Portable reproduction commands](evidence/ms4/austin_training/reproduce.md).

## LightGBM: baseline versus IPCW

The **combined v1** bundle has 90 encoded columns. With `legacy_min_year=2020`, the
actual training cohort was **63,065 episodes** (7,398 current + 55,667 legacy), with
**5,755 frozen validation episodes**. Seed 42, hyperparameters, data and preprocessor
were shared. IPCW changed both training-loss weights and validation early-stopping weights;
this was not a training-weight-only ablation. The pre-specified primary measure was the
equal-weight mean IPCW adoption Brier at d=0 and d=30, horizon=30 (lower is better).

| Validation measure | Baseline | IPCW |
|---|---:|---:|
| **Mean IPCW Brier** | **0.184030** | **0.184367** |
| d0 Brier / AUC | 0.161914 / 0.814336 | 0.162237 / 0.813270 |
| d30 Brier / AUC | 0.206146 / 0.716548 | 0.206498 / 0.715176 |
| d0 CITL (target 0) | -0.039092 | -0.036749 |
| d30 CITL (target 0) | 0.015666 | 0.009821 |

IPCW modestly improved calibration-in-the-large (CITL), but mean Brier worsened by
0.000337; both AUC and BSS also declined slightly. Descriptive binned calibration gaps
did not improve. **Keep baseline.** Validation also selected early stopping (118 versus
105 trees), so the small differences do not establish significance. The paired 90-column
preprocessor plus two landmark features gives the LightGBM model 92 inputs.
[Checked metrics, weights, calibration CSVs and artifact hashes](evidence/ms4/austin_training/lightgbm_ipcw/README.md).

## Cox: served-reference reproduction and a separate temporal experiment

**Served reference, not an experimental arm:** current-only v1 with its paired **86-column**
preprocessor reproduced `eval_served_median.py`: d0 median exceed rate **0.363571**, d30
**0.568858**. Remaining-stay medians/bounds matched served MS2 M1 for every validation
episode at both landmarks. This reference used all original train and selected alpha on
validation; it is not the earlier-period model below.

**Controlled temporal experiment:** fit coefficients on 5,225 train admissions before
2025-10-01, with outcomes observed only through that date (America/Chicago). Recensor
728 later events. Select alpha only inside train using an earlier calendar holdout.
Re-estimate the two cause-specific Breslow baselines on 2,105 October–December train
episodes observed through 2026-01-01, after excluding 68 episodes of animals already
seen in coefficient fitting. Include censored episodes; never unblind original event=0
using future snapshot outcomes. Both arms have identical coefficients, alpha, offsets,
86-column preprocessor, feature order and API median conversion.

| Frozen validation landmark | Median exceed: original → recent baseline (target 50%) | Median C-index: original → recent | Lower-bound-only: original → recent |
|---|---:|---:|---:|
| d0, n=5,755 | 34.90% → 38.20% | 0.5756 → 0.5727 | 0 → 0 |
| d30, n=881 | 58.45% → 52.31% | 0.5387 → 0.5374 | 1 → 5 |

These are **same-coefficient, different-baseline arms**, not a direct comparison with the
served reference. Both median calibration points moved toward 50%; d0 still predicts too
long. On the common 876 finite-median d30 episodes, exceedance also improved
(58.71% → 52.31%). Ranking declined slightly. All-at-risk survival Brier worsened slightly
at d0 and improved at d30. At d30 a lower bound means at least 60 remaining days, not an
exact 60-day estimate. Recent-cohort risk sets had only **3 episodes at day90**.
**Retain as a candidate; do not replace served Cox.**
[Full checked metrics, risk-set support, reference receipt and hashes](evidence/ms4/austin_training/cox_recalibration/README.md).

## Verification, limits and next step

Both experiments passed saved-model reload, real prediction-entry, feature-order and
preprocessor/matrix checks. Frozen validation labels and input hashes were unchanged.
Earlier software tests recorded 154 passed / 5 skipped; Cox helpers added 37 passing tests.
These checks are reused here; the GitHub handoff did not rerun training or score test.

The fixed 86-column Cox representation saw all original train covariates; frozen-cohort
selection is retrospective and historical ingestion timestamps are unavailable. Event-date
recensoring is not a fully prospective backtest. Legacy cross-system identity uncertainty
and administrative-censoring assumptions remain; IPCW does not resolve them. Shared raw
intake-feature tables contain other cohorts, but only train/validation rows were joined and
predicted. Test matrices, test labels and the master label table were excluded.

Before adopting Cox recalibration, obtain more mature follow-up and independent confirmation
under pre-specified ranking/coverage criteria. Freeze code, data, configuration and artifact
pairing before one final test evaluation; never use test to tune windows or parameters.
LightGBM adoption-probability findings do not establish improved Cox/LOS predictions.
