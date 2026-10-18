# FurCast Austin: Competing-Risks Data Rebuild and EDA (baseline_v1)

This report covers (1) how the Austin "current" dataset was rebuilt for a competing-risks setup, (2) a short primer on the survival-analysis terms used, (3) exploratory data analysis on the training split, and (4) validation results for competing-risks baselines and a days-only Ridge comparator.

## 1. Primer: how to read the numbers

### 1.1 The prediction problem

Each row is one shelter stay (an "episode"). From the moment an animal enters the shelter we follow it for up to 90 days and record **how** and **when** it leaves.

| Column | Meaning |
|---|---|
| `event_type = 1` | Left the shelter by **adoption** |
| `event_type = 2` | Left by **another route** (transfer, return to owner, euthanasia, death, etc.) |
| `event_type = 0` | **Censored**: we do not know the outcome (see 1.2) |
| `time` | Days from intake to the exit, or to the cutoff `C` if censored (minimum 0.5 days) |

### 1.2 Censoring

An animal is **censored** when we stop observing it before it has left, for example because it is still in the shelter on the cutoff date, or because it left after the cutoff. We know it stayed at least `time` days, but not what happens next. Dropping censored rows would bias results towards short stays, so survival methods keep them and use the information that they were still in the shelter up to `time`.

### 1.3 Competing risks

An animal can only leave once, and the two exit routes compete: once it is adopted it can no longer be transferred. This is why we estimate one curve per route instead of one "time to exit" curve.

### 1.4 CIF (cumulative incidence function)

`CIF_adopt(t)` is the probability that a newly admitted animal is **adopted within `t` days of intake**.

- It is cumulative, so it never decreases as `t` grows.
- The denominator is **all admitted animals**, including those that later leave through another route. It is **not** "the share of adoptable animals that were adopted".
- `CIF_other(t)` is the same for the other-exit route.
- `S(t) = 1 - CIF_adopt(t) - CIF_other(t)` is the probability the animal is **still in the shelter** at day `t`. The three always add to 1, which is why the stacked plots fill the whole panel (green = adoption, red = other exit, grey = still in shelter).

Example (train, overall):

| Day | CIF_adopt | CIF_other | Still in shelter |
|---|---|---|---|
| 30 | 0.302 | 0.371 | 0.327 |
| 60 | 0.460 | 0.395 | 0.145 |
| 90 | 0.525 | 0.404 | 0.071 |

So 52.5% of admitted animals are adopted within 90 days, 40.4% leave by another route, and about 7% are still there.

**Reading the slope.** The slope of a CIF curve over an interval is the share of all admitted animals that get adopted per day during that interval. A steep part means many adoptions are happening then. Our curves rise quickly in the first month and flatten after about day 60: most adoptions happen early, and the longer an animal stays, the less likely it is to be adopted on any given day. Do not read a steeper curve as "each animal is more likely to be adopted"; it also depends on how many animals are still left to be adopted.

**Estimator.** CIFs are Aalen-Johansen estimates (`lifelines.AalenJohansenFitter`) on a daily grid `t = 0..90`. The shaded bands and the CI columns in the CSVs are 95% confidence intervals.

### 1.5 Percentiles (p25, p50, p75, p90, p99)

`pX` is the value below which X% of the sample falls.

- **p50 (median):** half of the animals are at or below this many days.
- **p90:** 90% are at or below it; only the slowest 10% take longer.
- **p99:** only 1% take longer; it describes the tail.

Example: for adopted animals in train, p50 = 25 days and p90 = 70 days means half were adopted within 25 days and 90% within 70 days.

These percentiles are computed **only on animals that actually had the event** (for example adopted ones). Animals still in the shelter or censored are not in that sample, so true time-to-adoption is longer than these numbers suggest. In particular, the adoption-days distribution in section 3.3 is **truncated by the cutoff `C`** and is for reference only. The CIF is the correct tool for questions such as "what fraction is adopted within 30 days".

## 2. Data rebuild (Phase 1)

Source: the existing `results/austin_current/` tables. The original `austin_current` and `austin_current_arrays` outputs were not modified. New outputs are in `results/austin_current_competing/`. Run with:

```
python export_competing_arrays.py --input results/austin_current --out results/austin_current_competing
python -m unittest test_guards
```

### 2.1 Step 1: inspection and exclusion rules

Inspection statistics (status x event_cause, LOS percentiles, unresolved intake by month, zero-day exits, intake date range) are stored in `results/austin_current_competing/audit.json` under `step1_inspection`.

Key facts:
- 18,518 episodes in total; 17,192 are `cohort_eligible` (cat/dog and not euthanasia-request or dead-on-arrival intakes).
- Every "unresolved" episode has status `unmatched_unverified` (1,143) or a `quarantine_*` / `unresolved_before_reintake` status (70).
- Adoption length of stay (cohort-eligible exits): p50 20.9, p90 77.8, p95 112.2, p99 **218.7**, max 483.7 days. Other exits: p50 3.9, p90 20.1, p95 38.8, p99 116.8, max 417.6 days.
- Exits on day 0: 25 (all other-exit, none adoption). Exits under 0.5 days: 26 adoption and 1,743 other-exit.
- Intake dates range from 2025-05-05 to 2026-10-11.

Exclusion rules:
1. `quarantine_*` and `unresolved_before_reintake` are always excluded (70 unresolved rows; 40 of them cohort-eligible).
2. An unresolved episode with intake earlier than `2026-10-11 minus adoption p99` (about **2026-03-07**) is treated as a missing outcome record and excluded (119 rows; **106** cohort-eligible). By that point almost every adoption would have been recorded.
3. The remaining unresolved episodes (833 cohort-eligible) are treated as still in the shelter and censored.

The p99 threshold is computed on already-observed exits, which are right-truncated, so it is slightly low and the rule is somewhat conservative for long stays.

### 2.2 Step 2: splits and cutoff-based labels

- Split by intake time: train < 2026-01-01 <= validation < 2026-07-01 <= test. An animal never appears in more than one split (460 animals that cross a boundary are dropped).
- The old rule "exclude if the label is not available before the boundary" was removed. Those rows are back in their splits.
- Each split has its own cutoff `C`: train 2026-01-01, validation 2026-07-01, test 2026-10-11 19:00 (local, the data snapshot time).
- Coding per row: if the animal was adopted or exited another way **and** the exit time is `<= C`, then `event_type` is 1 or 2 and `time = exit - intake`. Everything else (unresolved, or exit after `C`) gets `event_type = 0` and `time = C - intake`. Finally `time = max(time, 0.5)`.
- Snapshot columns `event_cause_snapshot` and `duration_days_snapshot` are kept for analysis only and are not used as features.

| Split | n | Adoption (1) | Other exit (2) | Censored (0) | Censoring rate |
|---|---|---|---|---|---|
| train | 7,398 | 3,862 | 2,974 | 562 | 7.6% |
| validation | 5,755 | 2,081 | 2,735 | 939 | 16.3% |
| test | 3,440 | 1,268 | 1,544 | 628 | 18.3% |

Because later splits have less follow-up time, censoring rises from train to test, and the maximum follow-up is about 238, 175, and 102 days respectively. Model evaluation must handle censoring (for example IPCW-based metrics) and should stay within a 90-day horizon.

Rows excluded from all splits: 1,326 not cohort-eligible, 460 animals crossing a split boundary, 105 unresolved-with-missing-record, and 34 unresolved-with-quarantined-status.

### 2.3 Step 3: feature matrices

The preprocessor is fitted on **train only** and produces 86 columns for each split.
- `age_days_approx`: median imputation (plus a missing indicator), `log1p`, then standardisation.
- `intake_month`: sin/cos cyclic encoding.
- Categorical features (`species`, `intake_type`, `intake_condition`, `sex_at_intake`, `breed_at_intake`, `color_at_intake`): most-frequent imputation, then `OneHotEncoder(handle_unknown='ignore', min_frequency=20)`. Rare breeds and colors are pooled into an "infrequent" column.

### 2.4 Step 4: integrity checks

`audit.json` and `test_guards.py` verify:
- per-split totals, event counts, censoring rate, and `time` percentiles by outcome;
- no `animal_id` shared across splits;
- all `time > 0`;
- event rows satisfy `prediction_time + time <= C`;
- the feature matrix contains only allow-listed intake features and no outcome columns;
- how many unresolved rows were excluded in Step 1.

One deliberate exception: the 0.5-day floor pushes `prediction_time + time` slightly past `C` for 5 rows that were admitted and left within a few hours of the cutoff (1 in validation, 4 in test). For these rows the true exit time is checked instead (`outcome_time <= C`), and the count is recorded in `audit.json`.

## 3. EDA (training split only)

Train drives every conclusion below. Validation is used only to compare distributions. The test split was not examined. Numbers come from `eda_a*.csv`; figures are in `figures/`.

### 3.1 Outcome composition and time percentiles

| Split | Outcome | n | p25 | p50 | p75 | p90 (days) |
|---|---|---|---|---|---|---|
| train | adoption | 3,862 | 9.2 | 25.1 | 47.0 | 70.3 |
| train | other exit | 2,974 | 1.2 | 4.1 | 9.2 | 26.0 |
| train | censored | 562 | 18.6 | 45.5 | 103.5 | 161.5 |
| validation | adoption | 2,081 | 6.2 | 12.2 | 27.2 | 48.4 |
| validation | other exit | 2,735 | 0.9 | 3.8 | 6.0 | 12.8 |
| validation | censored | 939 | 7.5 | 19.4 | 43.3 | 84.3 |

For censored rows, `time` is the observed follow-up (days until `C`), not an exit time.

### 3.2 CIF by group (train, `CIF_adopt` / `CIF_other` at day 90)

Figures: `eda_cif_overall.png` and `eda_cif_by_*.png`. Each panel also shows `CIF_adopt(30/60/90)`.

| Group | Level | n | CIF_adopt(90) | CIF_other(90) |
|---|---|---|---|---|
| Overall | all | 7,398 | 0.525 | 0.404 |
| Intake type | Returns | 198 | 0.791 | 0.085 |
| | Owner Surrender | 658 | 0.681 | 0.226 |
| | Stray | 2,702 | 0.592 | 0.344 |
| | Community Animal - Program | 1,820 | 0.538 | 0.416 |
| | ACO - Impound | 1,499 | 0.332 | 0.557 |
| | Ambulance | 227 | 0.263 | 0.662 |
| Species | Cat | 4,575 | 0.559 | 0.395 |
| | Dog | 2,823 | 0.465 | 0.418 |
| Age at intake | under 6 months | 3,904 | 0.635 | 0.317 |
| | 6 months to 2 years | 1,182 | 0.505 | 0.390 |
| | 2 to 7 years | 1,727 | 0.382 | 0.506 |
| | 7 years or more | 362 | 0.290 | 0.638 |
| | unknown age | 223 | 0.093 | 0.852 |
| Sex | Female | 3,302 | 0.588 | 0.341 |
| | Male | 3,455 | 0.560 | 0.357 |
| | Unknown | 637 | 0.015 | 0.974 |
| Intake condition | Normal | 546 | 0.540 | 0.358 |
| | Injured | 224 | 0.353 | 0.519 |
| | Sick | 163 | 0.347 | 0.571 |
| | Neonate | 56 | 0.107 | 0.821 |
| | missing (`__MISSING__`) | 6,397 | 0.538 | 0.395 |

The CSV (`eda_a2_cif_by_group.csv`) lists every level, including groups with fewer than 100 animals that are not plotted; groups under 30 animals have no estimate.

### 3.3 Days to adoption (reference only, truncated)

Among train animals that were adopted: p10 = 6.0, p25 = 9.2, p50 = 25.1, p75 = 47.0, p90 = 70.3, p95 = 91.0, p99 = 145.0, max = 220.9 days. See `eda_adoption_days_hist.png` (log scale). The maximum is limited by the train cutoff, so this is not the full time-to-adoption distribution.

### 3.4 Time drift

| Series | n | CIF_adopt(30) | CIF_adopt(60) | CIF_adopt(90) |
|---|---|---|---|---|
| train, intake 2025 Q2 | 2,384 | 0.262 | 0.456 | 0.523 |
| train, intake 2025 Q3 | 2,841 | 0.336 | 0.485 | 0.553 |
| train, intake 2025 Q4 | 2,173 | 0.305 | 0.429 | 0.488 |
| train overall | 7,398 | 0.302 (0.292-0.313) | 0.460 (0.449-0.472) | 0.525 (0.513-0.537) |
| validation overall | 5,755 | 0.315 (0.302-0.328) | 0.396 (0.382-0.410) | 0.435 (0.421-0.449) |

Ranges in brackets are 95% confidence intervals. Validation is within the train interval at day 30 but about 6 points lower at day 60 and 9 points lower at day 90, with non-overlapping intervals. Over the same window validation's `CIF_other(90)` is 0.501 versus 0.404 in train, so fewer animals are adopted and more leave by other routes. Figure: `eda_adoption_cif_drift.png`.

### 3.5 Feature quality

- Rare-category pooling (`min_frequency=20`, fitted on train): breed has 156 levels in train, 128 of them pooled, covering 9.0% of train rows (10.4% of validation rows, plus 0.6% of validation rows with breeds unseen in train); color has 93 levels, 64 pooled, 4.3% of train rows (5.3% of validation); intake type 0.4%; the other features at most 0.2%.
- `intake_condition` is `__MISSING__` for about 83% of rows. The monthly share is between 0.80 and 0.90 with no abrupt break, but it drifts down slowly: about 0.87 on average for 2025-05 to 2025-11 and about 0.82 for 2025-12 to 2026-06. Missingness is also related to intake type: about 0.90 for Stray, Community Animal - Program and Owner Surrender, 0.71 for ACO - Impound, and 0.57 for Ambulance. Figure: `eda_intake_condition_missing_by_month.png`.

## 4. Conclusions

1. **Intake type is the strongest stratifier.** Returns and Owner Surrender are adopted most often (90-day CIF_adopt 0.79 and 0.68). ACO - Impound and Ambulance mostly leave by other routes (0.56 and 0.66). Stray animals are adopted often (0.59), and their other-exit share (0.34) is not high.
2. **`sex_at_intake = Unknown` is almost always an other-exit** (637 animals, 8.6% of train; CIF_other(90) = 0.97). Unknown age behaves similarly (0.85). These categories likely mark neonates or animals processed quickly, so they carry strong signal and should be kept as explicit categories.
3. **Age and species matter.** Animals under 6 months have `CIF_adopt(90)` of 0.64 versus 0.29 for 7 years or older; cats 0.56 versus dogs 0.47.
4. **`intake_condition` is informative but sparse.** Neonate (0.11), Injured (0.35) and Sick (0.35) are adopted much less than Normal (0.54). The 83% missing group looks like the overall population (0.54 vs 0.53), so the signal comes from the few non-Normal records.
5. **Most adoptions happen early.** Median time to adoption among adopted animals is 25 days (reference only), and the CIF flattens after about day 60.
6. **Validation is not identically distributed to train.** Adoption within 60/90 days is lower in validation by 6/9 points. Part of any validation calibration gap for `CIF_adopt` therefore comes from distribution shift and should not be blamed on the model alone.
7. **Feature drift risk.** The `intake_condition` missing rate declined slowly and depends on intake type; whether data-entry practice changed should be confirmed with the data owner.

## 5. Caveats

- Q4 2025 admissions have at most 91.6 days of follow-up, so their day-90 estimate relies on a few October admissions.
- Unresolved episodes after about 2026-03-07 are assumed to be still in the shelter. For the most recent intakes there is no way to tell this apart from missing records, which mainly affects the test split.
- The 0.5-day lower bound on `time` affects 527 train rows (7%) and 629 validation rows.
- Tied durations (mostly from that floor) are handled by lifelines with a tiny random jitter (1e-4 days, fixed seed 215).
- The lifelines Aalen-Johansen confidence-interval columns have mislabeled lower/upper names; `baseline_eda.py` takes the row-wise min and max instead.
- EDA is descriptive. Group differences are not causal, and the test split has not been looked at.

## 6. Files

| Path | Content |
|---|---|
| `results/austin_current_competing/` | Rebuilt labels, sparse matrices (`X_*.npz`), fitted preprocessor, `audit.json` |
| `baseline_eda.py` | Script that produces everything in section 3 (`python baseline_eda.py`) |
| `results/baseline_v1/eda_a1_*.csv` | Outcome composition and time percentiles |
| `results/baseline_v1/eda_a2_cif_by_group.csv` | CIF values at days 30/60/90 with 95% intervals, per group |
| `results/baseline_v1/eda_a3_adoption_days_quantiles.json` | Percentiles of time to adoption |
| `results/baseline_v1/eda_a4_*.csv` | Drift tables (train quarters, train vs validation) |
| `results/baseline_v1/eda_a5_*.csv` | Category frequencies, pooling summary, monthly missing rate |
| `results/baseline_v1/figures/eda_*.png` | All EDA figures |
| `eval_metrics.py`, `tests/test_eval_metrics.py` | Evaluation metrics and their unit tests |
| `scripts/run_eval.py` | Validation evaluation; writes `metrics_validation.json`, `metrics_validation_table.md`, calibration plots and the Ridge days distribution |
| `src/data_io.py`, `src/models/*.py` | Data loading with leakage guards; B0b lookup, M1 cause-specific Coxnet |
| `scripts/train_baselines.py` | Trains B0b, M1 and Ridge on train; writes predictions, models, alpha paths, `train_log.json` and figures |
| `tests/test_models.py` | Unit tests for the models and loaders |

## 7. Baseline evaluation (validation only; the test split is never used)

Run: `python scripts/train_baselines.py` then `python scripts/run_eval.py`. The evaluation reads `results/baseline_v1/predictions/{B0b,M1}_cif1.npy` (shape `(n_validation, 91)`, rows in `labels_validation.csv` order, column `t` = `CIF_adopt(t)`) and the separate Ridge days predictions; models without prediction files are skipped.

### 7.1 Metrics

- **IPCW competing-risks Brier score** at days 30, 60, 90 (lower is better). Animals whose outcome is still unknown at `t` (censored before `t`) get weight 0; the others are re-weighted by the inverse probability of not having been censored. The censoring distribution is a Kaplan-Meier estimate on the validation set, floored at 0.05.
- **Brier skill score (BSS)** = 1 - Brier(model) / Brier(null). 0 means no better than the null model; positive is better. The null model gives every animal the overall train CIF.
- **Calibration table** (deciles of predicted `CIF_adopt(90)`): mean prediction versus the observed Aalen-Johansen CIF in each bin; bins with fewer than 30 animals are flagged. **CITL** (calibration in the large) = mean prediction minus the overall observed CIF; positive means over-prediction.
- **C-index**: IPCW concordance for adoption up to day 90, using `CIF_adopt(90)` as the risk score. It is a cause-specific approximation (other exits and censoring are both treated as censored).
- **Days error**: predicted days are the 25th/50th/75th percentile of the adoption-time distribution conditional on being adopted within 90 days (animals with `CIF_adopt(90) < 0.1` get no days). Errors are scored on animals actually adopted within 90 days **and admitted on or before 2026-04-02 (00:00 local, exactly 90 days before the validation cutoff)**, i.e. animals that had a full 90 days of follow-up; this is 2,172 of the 5,755 validation animals, of which 1,001 were adopted within 90 days. Later admissions are excluded because their adopted-within-90-days subset is cut short by the cutoff and favours quick adoptions. Signed error = predicted minus actual (negative means predicted too short); coverage is how often the actual day falls inside the 25th-75th percentile range.

### 7.2 Results

| Model | Brier@30 | Brier@60 | Brier@90 | BSS@90 | C-index | C-index (robust) | Days MAE | Days MedAE | Signed error | Interval coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| null (train Aalen-Johansen baseline) | 0.216 | 0.243 | 0.254 | 0.000 | 0.500 | 0.500 | 17.32 | 17.59 | 4.08 | 0.425 |
| B0b (grouped Aalen-Johansen lookup) | 0.198 | 0.217 | 0.224 | 0.118 | 0.578 | 0.561 | 16.34 | 15.78 | 2.69 | 0.425 |
| M1 (cause-specific Coxnet) | 0.194 | 0.207 | 0.212 | 0.163 | 0.614 | 0.598 | 16.28 | 15.13 | 3.52 | 0.427 |
| Ridge (days-only regression comparator) | — | — | — | — | — | — | 14.23 | 9.66 | -5.46 | — |

CITL@90 (mean predicted minus observed CIF_adopt(90); observed validation value is 0.435): null +0.090, B0b +0.071, M1 +0.049. The null model's value is exactly the train-versus-validation drift found in the EDA (0.525 versus 0.435), so a positive CITL alone is not evidence of a bug. M1 is below the +0.05 to +0.13 range the checks expected: its mean prediction is 0.484, not 0.525, because it uses covariates and the validation population contains more low-adoption animals (for example unknown sex). Its calibration is still too high in the upper deciles (predicted 0.61-0.74 against observed 0.54-0.69), so the drift is not only a change in animal mix. Plot: `figures/calibration_M1_t90.png`.

The days columns are computed only on animals adopted within 90 days and admitted on or before 2026-04-02 (1,001 animals; the same rows for every model). The days predictions of B0b and M1 are only slightly better than null (MedAE 15.1-15.8 days against 17.6, MAE 16.3 against 17.3), so neither model has learned much about timing. The signed errors are positive (predicted too long). Ridge has the lowest days MAE (14.23) but underpredicts by 5.46 days on average; it is a deliberately limited comparator, not a model-selection candidate. It ignores censoring and competing exits, cannot estimate adoption probability, and a short prediction is harmful for slow-track shelter planning despite lowering MAE on this right-skewed duration distribution.

### 7.3 Evaluation checks

- **Subgroup consistency:** because the intake-type Brier scores use the same censoring estimate and divide by the group size, the group-size-weighted sum of the group Brier@90 values equals the overall Brier@90. `run_eval.py` raises an error if the difference exceeds 1e-12 (observed: 0.2538924527055767 versus 0.25389245270557664 for null).
- **IPCW weights (validation):** the censoring survival is G(30) = 0.741, G(60) = 0.537 and G(90) = 0.354. G(90) is well below 1 because about 63% of validation animals were admitted in April-June and have under 90 days of follow-up, but it is far from the 0.05 floor: the floor was never applied and the largest weight at t = 90 is about 2.8. The `G_FLOOR` check is recorded under `ipcw` in `metrics_validation.json`; if it ever triggers, the t = 90 metrics rest on very few animals and this must be stated alongside the results.

### 7.4 Result checks

| Check | Expected | Observed | Status |
|---|---|---|---|
| Subgroup Brier sums to overall | exact | exact (1e-12) | pass |
| B0b BSS@90 | > 0 | 0.118 | pass |
| B0b C-index | clearly above 0.5 | 0.578 | pass |
| CITL@90 of B0b | near +0.09 | +0.071 | pass |
| CITL@90 of M1 | near +0.09 | +0.049 | slightly below the range, explained above |
| M1 mean `p_adopt` | near 0.525 | 0.484 | within +-0.05 |
| M1 against B0b | higher BSS and C-index | 0.163 and 0.614 against 0.118 and 0.578 | pass |

Where the gains come from: Brier@90 for animals with unknown sex (663 of 5,755 validation animals) is 0.271 for null, 0.041 for B0b and 0.010 for M1. For the other 5,092 animals it is 0.252, 0.248 and 0.239. Almost all of the improvement of both models over null therefore comes from recognising unknown-sex animals, which are nearly always other exits. Among known-sex animals B0b is barely better than null and M1 only modestly better. The robust C-index and subgroup report in the next steps are needed to quantify this.

### 7.5 Next steps

- Drift-free skill score, using the validation set's own overall CIF as the null model.
- Drift-adjusted calibration table.
- A robust C-index after removing animals with unknown sex or unknown age.
- Miss rate: share of animals actually adopted with `P_adopt < 0.1`.
- Full subgroup report (species, sex, age group, intake condition, intake period).
- A non-linear or time-varying model (M2), motivated by the proportional-hazards check in section 8.4 and by the small gain of M1 among known-sex animals.

## 8. Baseline models (train only; test never used)

### 8.1 Methods

- **Labels:** censoring-aware labels with per-split cutoffs `C` (section 2).
- **Brier score:** the censoring distribution `G` is estimated on the validation set. At tied times, animals that truly left are removed from the censoring Kaplan-Meier risk set first. Subgroup Brier scores reuse the overall `G` and are not re-estimated per group.
- **C-index:** `sksurv.metrics.concordance_index_ipcw`, which estimates the censoring distribution from the train labels. This differs from the source of `G` used in the Brier score; it is a design of the library.
- **Conditional days:** the smallest day `t` with `CIF(t) >= q * CIF(90) - 1e-9` (tolerance for floating point).
- **Assumption and limitation:** IPCW assumes censoring is independent of the outcome. Censoring here is set by the cutoff date and so this largely holds, but the EDA found drift between train and validation, which may introduce a slight bias.
- **Random seed:** 42.
- **Leakage guards** (`src/data_io.py`): feature names must not contain outcome-related words (`outcome`, `event`, `duration`, `split`, `label`, `status`, `followup`); `time` is deliberately not on this list because it would reject legitimate names such as `intake_month`. Train and validation share no `animal_id`; matrix rows are checked against `matrix_row`; the intake-feature join must not change the row count.

### Ridge days-only comparator

Ridge regression uses only the 3,862 train animals with `event_type == 1`, fitting `log(1 + time)` with the same 86 preprocessed features as M1. `GridSearchCV` selects `alpha` by 5-fold `GroupKFold` grouped on `animal_id`, using negative MAE on the log scale; `alpha = 10` (not a candidate endpoint), and the chosen estimator is refit on all adopted training rows. It represents the direct regression alternative: ignore censoring and competing exits, and answer only “if adopted, how many days?”.

Predictions are transformed with `expm1` and are not clipped. On all 5,755 validation animals they range from 3.61 to 76.76 days (median 22.27); none exceed 90 days. The validation histogram is `figures/ridge_days_distribution.png`; predicted and actual p25/p50/p75 on the common full-follow-up evaluation subset are 11.46/15.58/18.61 and 6.12/12.08/30.10 days, respectively.

On the shared evaluation subset (admitted by 2026-04-02, adopted within 90 days; n = 1,001), Ridge MAE is 14.23 days, MedAE 9.66 days, and mean signed error -5.46 days. The signed error is not uniform: it is -9.39 days for ACO - Impound (n = 222), -7.28 for Stray (n = 254), -5.57 for Owner Surrender (n = 222), and +0.05 for Community Animal - Program (n = 255). M1's signed errors on those groups are +0.13, +0.63, +5.84 and +7.16 days, respectively; all four groups have at least 50 evaluation animals.

#### Complete-follow-up training diagnostic

For the section 5c truncation-bias diagnostic, a separate “Ridge (complete follow-up)” is fit only on train adoptions admitted by 2025-10-03 with `time <= 90` (n = 2,856), using the same features, alpha grid, grouped folds and scoring. Its selected `alpha` is also 10. Evaluated on the exact same 1,001 validation animals, its MAE is 16.18 and signed error is +1.82 days, compared with -5.46 days for the main Ridge. The clear reduction and sign reversal indicate that train-label truncation is the main source of the original underprediction, rather than the log-scale Ridge form alone. This is only a bias-source diagnostic: it is not included as a model-selection candidate or in the primary result table; it is a starting point for a future conditional-days model.

### 8.2 B0b (Aalen-Johansen lookup)

| Model | Group | Fallback | Groups with n >= 50 (train) | Validation animals served by full group / fallback / overall |
|---|---|---|---|---|
| B0b | intake_type x sex_unknown | intake_type | 11 full, 8 fallback | 5,632 / 38 / 85 |

A group needs at least 50 training animals to get its own curve; otherwise the animal gets the fallback curve and then the overall train curve. Group sizes are in `train_log.json`. B0b's 85 animals on the overall curve have intake types that are too rare in train.

### 8.3 M1 (cause-specific Coxnet)

Two elastic-net Cox models (`CoxnetSurvivalAnalysis`, `l1_ratio = 0.1`), one for adoption and one for other exit, with the other cause and censoring treated as censored in each. Regularisation is needed because the one-hot columns of each category group are collinear. The curves are combined into `CIF_adopt`, `CIF_other` and `S(t)`.

- **Tuning:** the alpha of each model is chosen on **validation** by IPCW C-index among the alphas on the fitted path, taking the strongest alpha within 0.002 of the best. The validation metrics of M1 are therefore slightly optimistic, because validation was also used to choose alpha.
- **Selected:** adoption alpha = 0.00159 (path index 61 of 93, C-index 0.6275, best 0.6294, 73 of 86 coefficients non-zero); other exit alpha = 0.00222 (index 66 of 98, C-index 0.6264, best 0.6282, 76 non-zero). Neither is at the end of the path. The full path is in `coef_tables/m1_alpha_path.csv`.
- **Fix to the CIF combination:** the plain sum `S(t-1) * dL_k` produced `CIF_other` values above 1 (up to 2.56 for unknown-sex animals with no recorded age), because their cumulative hazard jumps by more than 1 in a single day. `combine_cause_specific` instead treats the hazard as constant within each day: the exit probability `S(t-1) * (1 - exp(-dL))` is split between the causes in proportion to `dL_k / dL`. For small increments both rules agree, and the identity `CIF1 + CIF2 + S = 1` now holds to rounding error.

### 8.4 M1 coefficients and proportional-hazards check

Coefficients are in `coef_tables/m1_coef.csv` (hazard ratios `hr_*` are per one-hot column, relative to the other levels of the same category). The largest by absolute adoption coefficient:

| Feature | Adoption HR | Other-exit HR | Opposite sign |
|---|---|---|---|
| sex_at_intake = Unknown | 0.39 | 2.84 | yes |
| breed = Chihuahua - Smooth | 2.39 | 1.21 | no |
| breed = Chihuahua - Long-hair | 2.28 | 1.14 | no |
| breed = American Pit Bull Terrier | 0.52 | 0.79 | no |
| breed = Schnauzer - Miniature | 1.78 | 0.94 | yes |
| breed = Pointer | 0.65 | 0.93 | no |
| sex_at_intake = Female | 1.53 | 0.60 | yes |
| breed = Yorkshire Terrier | 1.48 | 1.11 | no |
| breed = American Bulldog | 0.68 | 1.23 | yes |
| breed = Siamese | 1.45 | 1.00 | no |
| sex_at_intake = Male | 1.40 | 0.59 | yes |
| intake_type = Shelter Offspring | 0.72 | 0.86 | no |
| intake_type = ACO - Impound | 0.73 | 1.41 | yes |
| intake_type = Owner Surrender | 1.34 | 0.64 | yes |
| intake_condition = Neonate | 0.75 | 2.17 | yes |

33 of the 86 features have opposite signs for the two causes. Sex Unknown, ACO - Impound, Neonate and Ambulance push towards other exit, and Owner Surrender, Returns, and known sex push towards adoption. Because the sex categories are collinear, the Female and Male coefficients should be read relative to Unknown.

Proportional-hazards check (`figures/ph_check_intake_type.png`, `figures/ph_check_species.png`; log(-log S) against log t for adoption, other exits treated as censored). For proportional hazards the lines of different groups should be parallel.

- **intake_type:** Stray, Community Animal - Program, ACO - Impound and Ambulance are roughly parallel, but Owner Surrender starts far higher (adopted much faster early) and converges towards the others after about day 50. The proportional-hazards assumption does not hold for Owner Surrender.
- **species:** cats and dogs overlap for the first 20 days or so and then diverge, with cats having the higher adoption hazard later. The assumption is approximately fine early and violated later.

No correction was made in this phase; it is a reason to try a time-varying or non-linear model next.

### 8.5 Limitations

- The p99 threshold used to drop unresolved records may be aggressive and may exclude a few unresolved animals that really were still in the shelter.
- Predicted days describe time to adoption given adoption within 90 days.
- M1's alpha was selected on the same validation set that is used for reporting.
- `CIF_adopt` of M1 remains over-predicted in the upper deciles; drift-adjusted calibration is a next step.
