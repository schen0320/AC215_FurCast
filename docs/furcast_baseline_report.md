# FurCast Austin: Competing-Risks Baseline for Adoption Probability and Time to Adoption (baseline_v1)

This report covers (1) a short primer on the survival-analysis terms used, (2) the data and labels, (3) exploratory data analysis on the training split, (4) the baseline models and how they turn into the two outputs we need (adoption probability and days to adoption), and (5) validation results, findings, limitations and next steps. The test split has not been used.

**Model names used in this report**

| Name in this report | Code id | Role |
|---|---|---|
| Population-average baseline | `null` | Every animal gets the overall train CIF; reference for the Brier skill score |
| Intake-type × sex-unknown lookup | `B0b` | Grouped Aalen-Johansen lookup; strongest simple reference |
| Cause-specific Cox (CS-Cox) | `M1` | **The baseline model of this phase** |
| Ridge (adopted-only) | `Ridge` | Days-only regression comparator; not a selection candidate |

## 1. Primer: how to read the numbers

### 1.1 The prediction problem

Each row is one shelter stay (an "episode"). From the moment an animal enters the shelter we follow it for up to 90 days and record **how** and **when** it leaves.

| Column | Meaning |
|---|---|
| `event_type = 1` | Left the shelter by **adoption** |
| `event_type = 2` | Left by **another route** (transfer, return to owner, euthanasia, death, etc.) |
| `event_type = 0` | **Censored**: we do not know the outcome (see 1.2) |
| `time` | Days from intake to the exit, or to the cutoff `C` if censored (minimum 0.5 days) |

At intake we do not know whether an animal will be adopted. A model that predicts "days to adoption" for every animal would silently assume that it will be adopted. We therefore predict **both** the probability of adoption and the time to adoption given adoption.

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

**Reading the slope.** The slope of a CIF curve over an interval is the share of all admitted animals that get adopted per day during that interval. Our curves rise quickly in the first month and flatten after about day 60: most adoptions happen early. A steeper curve does not mean "each animal is more likely to be adopted"; it also depends on how many animals are still left to be adopted.

**Estimator.** Empirical CIFs are Aalen-Johansen estimates on a daily grid `t = 0..90`. Shaded bands and CI columns in the CSVs are 95% confidence intervals.

### 1.5 Percentiles (p25, p50, p75, p90, p99)

`pX` is the value below which X% of the sample falls (p50 is the median). Percentiles of days are computed **only on animals that actually had the event**, so they are truncated by the cutoff and understate true time to adoption. The CIF is the correct tool for questions such as "what fraction is adopted within 30 days".

## 2. Data

### 2.1 Scope: current data only

This phase uses only the Austin "current" dataset (intakes from 2025-05-05 to 2026-10-11). The legacy Austin data was **not** used. This limits the analysis in several ways:

- **Short training window.** Train covers about eight months of intakes (May to December 2025), less than a full seasonal cycle. Seasonal effects and the drift seen in section 3.4 cannot be separated.
- **Short follow-up.** Maximum follow-up is about 238 days in train, 175 in validation and 102 in test, which forces the 90-day prediction horizon.
- **Small samples for rare categories.** 128 of 156 breed levels are pooled into an "infrequent" column.

Next phase: clean the legacy data, harmonise its schema with the current data (category labels, intake-condition coding, outcome mapping), apply the same cohort rules and cutoff-based censoring, and retrain and re-evaluate with the same pipeline (section 9).

### 2.2 Labels and splits

- **Splits by intake time:** train < 2026-01-01 <= validation < 2026-07-01 <= test. An animal never appears in more than one split.
- **Cutoff-based censoring:** each split is labelled as if observed only up to its own cutoff `C` (train 2026-01-01, validation 2026-07-01, test 2026-10-11 19:00, the snapshot time). An exit at or before `C` gives `event_type` 1 or 2 and `time = exit - intake`; anything else (still in shelter, or exit after `C`) gives `event_type = 0` and `time = C - intake`. `time` is floored at 0.5 days. This replaces an earlier rule that dropped rows whose label was not yet available, which biased the data towards short stays.
- **Unresolved episodes** (no matched outcome record): those with conflicting status are excluded; those admitted before about 2026-03-07 (snapshot minus the adoption p99 of 218.7 days) are treated as missing outcome records and excluded; the remaining 833 are treated as still in the shelter and censored.

| Split | n | Adoption (1) | Other exit (2) | Censored (0) | Censoring rate |
|---|---|---|---|---|---|
| train | 7,398 | 3,862 | 2,974 | 562 | 7.6% |
| validation | 5,755 | 2,081 | 2,735 | 939 | 16.3% |
| test | 3,440 | 1,268 | 1,544 | 628 | 18.3% |

Of 18,518 episodes, the following were excluded from all splits: 1,326 not cohort-eligible (only cats and dogs, excluding euthanasia-request and dead-on-arrival intakes), 460 animals crossing a split boundary, 105 unresolved with a missing record, and 34 unresolved with a quarantined status.

**Features.** Eight intake-time fields, preprocessed on train only into 86 columns: `age_days_approx` (median imputation with a missing indicator, `log1p`, standardised), `intake_month` (sin/cos), and one-hot `species`, `intake_type`, `intake_condition`, `sex_at_intake`, `breed_at_intake`, `color_at_intake` (`min_frequency=20`, rare levels pooled). Leakage guards check that no outcome-related column enters the matrix and that no `animal_id` is shared across splits.

## 3. EDA (training split only)

Train drives every conclusion below. Validation is used only to compare distributions. Numbers come from `eda_a*.csv`; figures are in `figures/`.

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

### 3.3 Days to adoption (reference only, truncated)

Among train animals that were adopted: p10 = 6.0, p25 = 9.2, p50 = 25.1, p75 = 47.0, p90 = 70.3, p95 = 91.0, p99 = 145.0, max = 220.9 days. The maximum is limited by the train cutoff.

### 3.4 Time drift

| Series | n | CIF_adopt(30) | CIF_adopt(60) | CIF_adopt(90) |
|---|---|---|---|---|
| train, intake 2025 Q2 | 2,384 | 0.262 | 0.456 | 0.523 |
| train, intake 2025 Q3 | 2,841 | 0.336 | 0.485 | 0.553 |
| train, intake 2025 Q4 | 2,173 | 0.305 | 0.429 | 0.488 |
| train overall | 7,398 | 0.302 (0.292-0.313) | 0.460 (0.449-0.472) | 0.525 (0.513-0.537) |
| validation overall | 5,755 | 0.315 (0.302-0.328) | 0.396 (0.382-0.410) | 0.435 (0.421-0.449) |

Validation is within the train interval at day 30 but about 6 points lower at day 60 and 9 points lower at day 90. Validation's `CIF_other(90)` is 0.501 versus 0.404 in train: fewer animals are adopted and more leave by other routes.

### 3.5 Feature quality

- Rare-category pooling: breed has 156 levels in train, 128 pooled (9.0% of train rows, 10.4% of validation rows, plus 0.6% of validation rows with breeds unseen in train); color has 93 levels, 64 pooled (4.3% of train rows).
- `intake_condition` is `__MISSING__` for about 83% of rows. The monthly share drifts down slowly (about 0.87 for 2025-05 to 2025-11, about 0.82 for 2025-12 to 2026-06) and depends on intake type (about 0.90 for Stray, 0.71 for ACO - Impound, 0.57 for Ambulance).

### 3.6 EDA conclusions

1. **Intake type is the strongest stratifier.** Returns and Owner Surrender are adopted most often (90-day CIF_adopt 0.79 and 0.68); ACO - Impound and Ambulance mostly leave by other routes.
2. **`sex_at_intake = Unknown` is almost always an other exit** (CIF_other(90) = 0.97); unknown age behaves similarly (0.85). These categories likely mark neonates or animals processed quickly and are kept as explicit categories.
3. **Age and species matter.** Under 6 months 0.64 versus 0.29 for 7 years or older; cats 0.56 versus dogs 0.47.
4. **`intake_condition` is informative but sparse.** Neonate, Injured and Sick are adopted much less than Normal; the signal comes from the few non-Normal records.
5. **Most adoptions happen early**, and the CIF flattens after about day 60.
6. **Validation is not identically distributed to train.** Part of any validation calibration gap comes from distribution shift and should not be blamed on the model alone.

## 4. Models

All models are trained on train only. Validation is used for alpha selection (CS-Cox only) and evaluation. Random seed 42.

### 4.1 Reference baselines

- **Population-average baseline:** every animal gets the overall train Aalen-Johansen CIF. It is the null model in the Brier skill score.
- **Intake-type × sex-unknown lookup:** an Aalen-Johansen CIF for each `intake_type × (sex = Unknown)` group with at least 50 training animals; smaller groups fall back to the `intake_type` curve and then to the overall curve. Validation animals served by full group / fallback / overall: 5,632 / 38 / 85. It uses the two strongest EDA signals and is the hardest simple rule to beat.

### 4.2 Cause-specific Cox (CS-Cox)

Two elastic-net Cox models (`CoxnetSurvivalAnalysis`, `l1_ratio = 0.1`), one for adoption and one for other exit. In each model the other cause and true censoring are treated as censored. Regularisation is needed because the one-hot columns of each category are collinear.

- **Tuning:** for each model, alpha is chosen on validation by IPCW C-index among the alphas on the fitted path, taking the strongest alpha within 0.002 of the best. Adoption: alpha = 0.00159 (path index 61 of 93, C-index 0.6275, best 0.6294, 73 non-zero coefficients). Other exit: alpha = 0.00222 (index 66 of 98, C-index 0.6264, best 0.6282, 76 non-zero). Neither is at the end of the path.
- **Combining into curves:** for each animal the two cumulative hazards `L_adopt(t)` and `L_other(t)` are evaluated on the daily grid. Within each day the hazard is treated as constant: the probability of leaving that day is `S(t-1) * (1 - exp(-dL))` with `dL = dL_adopt + dL_other`, and it is split between the two causes in proportion to `dL_k / dL`. Accumulating these gives `CIF_adopt`, `CIF_other` and `S(t)`, which add to 1 exactly. The simpler first-order rule `S(t-1) * dL_k` produced `CIF_other` values above 1 (up to 2.56 for unknown-sex animals with no recorded age), whose cumulative hazard jumps by more than 1 in a single day.

### 4.3 From curves to predictions: probability and days

Every curve model (the two reference baselines and CS-Cox) gives each animal an adoption curve `CIF_adopt(t)`, `t = 0..90`. Both outputs are read from that one curve:

| Output | How it is read | Question it answers |
|---|---|---|
| Adoption probability | `P_adopt = CIF_adopt(90)` | Will this animal be adopted within 90 days? |
| Median days | Smallest `t` with `CIF_adopt(t) >= 0.5 * P_adopt` | If adopted within 90 days, around which day? |
| Days interval | Same rule with 0.25 and 0.75 | How uncertain is the timing? |
| Slow-track probability | `S(30)` | Is the animal likely still in the shelter at day 30? |

If `P_adopt < 0.1`, no days are shown ("adoption within 90 days unlikely"), because the conditional days are unstable and of little use. Probability and days must be shown together: the days are conditional on adoption within 90 days, for example

> Adoption probability within 90 days: 62%. If adopted, expected around day 18 (day 8 to day 45). Probability still in the shelter at day 30: 35%.

Three validation examples were selected nearest to the CS-Cox `P_adopt` p10, p50 and p90. The low example is below the `P_adopt < 0.1` threshold, so its conditional days are intentionally not shown.

![CS-Cox adoption curves for low-, medium- and high-probability validation examples](figures/cs_cox_representative_curves.svg)

| Case (probability quantile) | Species | Intake type | Sex | Approx. age (days) | Intake condition | `P_adopt` | Days q25 / q50 / q75 | `P_still_30` |
|---|---|---|---|---:|---|---:|---|---:|
| Low (p10) | Cat | Stray | Unknown | 1.8 | Missing | 0.0876 | Not shown (`P_adopt < 0.1`) | 0.1403 |
| Medium (p50) | Cat | Stray | Female | 75.7 | Missing | 0.5507 | 9 / 23 / 43 | 0.2921 |
| High (p90) | Dog | Stray | Female | 41.7 | Missing | 0.6898 | 8 / 12 / 27 | 0.1487 |

### 4.4 Ridge (adopted-only) comparator

Ridge regression on `log(1 + time)`, using only the 3,862 train animals with `event_type == 1` and the same 86 features. Alpha is chosen by 5-fold `GroupKFold` grouped on `animal_id` (so repeat intakes of one animal never sit on both sides of a fold), scored by MAE on the log scale; alpha = 10 (not a candidate endpoint), refit on all adopted training rows. Predictions are `expm1` of the fitted value, not clipped; on validation they range from 3.61 to 76.76 days (median 22.27).

It represents the direct regression approach: ignore censoring and competing exits and answer only "if adopted, how many days?". It cannot estimate adoption probability and is not a model-selection candidate.

## 5. Evaluation design (validation only)

- **IPCW competing-risks Brier score** at days 30, 60, 90 (lower is better). Animals censored before `t` get weight 0; the others are weighted by the inverse probability of not having been censored. The censoring distribution `G` is a Kaplan-Meier estimate on validation; at tied times, animals that truly left leave the censoring risk set first. `G` is floored at 0.05.
- **Brier skill score (BSS)** = 1 - Brier(model) / Brier(population-average baseline). 0 means no better than the population average.
- **Calibration** at day 90: deciles of predicted `CIF_adopt(90)` versus the observed Aalen-Johansen CIF per decile (bins under 30 animals flagged), and **CITL** = mean prediction minus overall observed CIF (positive means over-prediction).
- **C-index:** IPCW concordance for adoption up to day 90 (`sksurv.metrics.concordance_index_ipcw`), with `CIF_adopt(90)` as the risk score. It is a cause-specific approximation, and by library design it estimates censoring from the train labels, unlike the Brier score. A **robust C-index** repeats it after removing animals with unknown sex or unknown age (779 removed: 663 unknown sex, 335 unknown age, 219 both; 4,976 kept, of which 2,027 adopted within 90 days).
- **Days error:** scored only on validation animals admitted on or before 2026-04-02 (90 days before the validation cutoff, so every one had a full 90 days of follow-up) and adopted within 90 days: 1,001 of the 2,172 fully followed animals. Later admissions are excluded because their adopted subset is cut short by the cutoff and favours quick adoptions. Signed error = predicted minus actual (negative = too short); coverage = share of actual days inside the predicted 25th-75th percentile range. All four scored models (population average, lookup, CS-Cox and Ridge) have `n=1,001` and `n_nan_dropped=0`; none of these animals were omitted for `P_adopt < 0.1`.
- **IPCW weights:** G(30) = 0.741, G(60) = 0.537, G(90) = 0.354; the floor was never applied and the largest weight at day 90 is about 2.8. Day-90 metrics rest on the roughly 35% of validation animals followed for 90 days.
- **Subgroup check:** intake-type Brier scores reuse the overall `G`; their size-weighted sum equals the overall Brier@90 to 1e-12, which `run_eval.py` asserts.

## 6. Results

### 6.1 Main results

| Model | Brier@30 | Brier@60 | Brier@90 | BSS@90 | C-index | C-index (robust) | CITL@90 |
|---|---|---|---|---|---|---|---|
| Population-average baseline | 0.216 | 0.243 | 0.254 | 0.000 | 0.500 | 0.500 | +0.090 |
| Intake-type × sex-unknown lookup | 0.198 | 0.217 | 0.224 | 0.118 | 0.578 | 0.561 | +0.071 |
| CS-Cox | **0.194** | **0.207** | **0.212** | **0.163** | **0.614** | **0.598** | +0.049 |

| Model | Days n | Missed (`n_nan_dropped`) | Days MAE | Days MedAE | Signed error | Interval coverage |
|---|---:|---:|---:|---:|---:|---:|
| Population-average baseline | 1,001 | 0 | 17.32 | 17.59 | +4.08 | 0.425 |
| Intake-type × sex-unknown lookup | 1,001 | 0 | 16.34 | 15.78 | +2.69 | 0.425 |
| CS-Cox | 1,001 | 0 | 16.28 | 15.13 | +3.52 | 0.427 |
| Ridge (adopted-only) | 1,001 | 0 | 14.23 | 9.66 | -5.46 | — |

CS-Cox is the best model on every probability metric, and the ranking population average < lookup < CS-Cox holds at days 30, 60 and 90.

### 6.2 Calibration and drift

The population-average baseline's CITL of +0.090 equals the train-versus-validation drift found in the EDA (0.525 versus 0.435), so a positive CITL alone is not a bug. CITL falls as models use more covariates (+0.090, +0.071, +0.049). CS-Cox's mean prediction is 0.484 rather than 0.525 because the validation population contains more low-adoption animals (for example unknown sex: 11.5% of validation versus 8.6% of train), which the covariates pick up. Roughly 0.04 of the drift is therefore a change in animal mix that CS-Cox explains, and the remaining 0.05 is a change in adoption rates for similar animals that intake features cannot explain. CS-Cox still over-predicts in the upper deciles (predicted 0.61-0.74 against observed 0.54-0.69). Plot: `figures/calibration_M1_t90.png`.

### 6.3 Where the gains come from

| Brier@90 | Population average | Lookup | CS-Cox |
|---|---|---|---|
| Unknown sex (663 animals) | 0.271 | 0.041 | 0.010 |
| Known sex (5,092 animals) | 0.252 | 0.248 | 0.239 |

Most of the Brier improvement over the population average comes from recognising unknown-sex animals, which are nearly always other exits. Among known-sex animals the lookup barely improves on the population average (skill about 0.02) and CS-Cox modestly (about 0.05).

Ranking ability is a different picture: removing unknown-sex and unknown-age animals lowers CS-Cox's C-index only from 0.614 to 0.598, still above the lookup's 0.561. So CS-Cox's discrimination does not mainly come from these easy cases, and its other features (age, breed, intake condition) do rank ordinary animals. That discrimination is moderate overall (about 0.60).

### 6.4 Days to adoption and the Ridge comparator

The days predictions of the curve models are only slightly better than the population average (CS-Cox MAE 16.28 versus 17.32), and all of them predict too long by 2.7 to 4.1 days, consistent with the drift towards fewer late adoptions in 2026.

Ridge has the lowest MAE but underpredicts by 5.46 days on average. On the evaluation subset its predicted p25/p50/p75 are 11.46/15.58/18.61 days against actual 6.12/12.08/30.10: its predictions are compressed towards short stays. On a right-skewed duration distribution, consistently guessing short lowers MAE, so the low MAE does not mean better predictions; for slow-track planning, under-predicting the stay is the harmful direction. The bias varies by intake type:

| Intake type (n) | Ridge signed error | CS-Cox signed error |
|---|---|---|
| ACO - Impound (222) | -9.39 | +0.13 |
| Stray (254) | -7.28 | +0.63 |
| Owner Surrender (222) | -5.57 | +5.84 |
| Community Animal - Program (255) | +0.05 | +7.16 |

**Truncation-bias diagnostic.** A separate "Ridge (complete follow-up)" was fit only on train adoptions admitted on or before 2025-10-03 with `time <= 90` (n = 2,856), with the same features, alpha grid, grouped folds and scoring (alpha again 10). On the same 1,001 validation animals its MAE is 16.18 days and its signed error is +1.82 days, against -5.46 days for the main Ridge. This is conservative evidence: restricting to `time <= 90` removes long adoptions and by itself would push predictions shorter, yet predictions became about 7 days longer. Train-label truncation is therefore the main source of the main Ridge model's underprediction, not the log-scale Ridge form. The remaining +1.82 days matches the direction and size of the curve models' errors (drift). Once truncation is removed, Ridge and CS-Cox have nearly the same day-level error (16.18 versus 16.28), so intake-time features carry limited information about adoption timing regardless of model form. This diagnostic is not a selection candidate and is not in the main table; it is the starting point for the conditional-days model planned next.

### 6.5 CS-Cox coefficients and proportional-hazards check

Coefficients are in `coef_tables/m1_coef.csv` (hazard ratios per one-hot column). The largest by absolute adoption coefficient:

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

33 of the 86 features push the two causes in opposite directions, which is why modelling the exit routes separately matters. Because the sex categories are collinear, Female and Male should be read relative to Unknown.

Proportional-hazards check (`figures/ph_check_*.png`, log(-log S) against log t for adoption):

- **intake_type:** most types are roughly parallel, but Owner Surrender starts far higher (adopted much faster early) and converges towards the others after about day 50, so the assumption does not hold for it.
- **species:** cats and dogs overlap for about 20 days and then diverge, with cats having the higher adoption hazard later.

No correction was made in this phase; it motivates a time-varying or non-linear model.

### 6.6 Result checks

| Check | Expected | Observed | Status |
|---|---|---|---|
| Subgroup Brier sums to overall | exact | exact (1e-12) | pass |
| Lookup BSS@90 | > 0 | 0.118 | pass |
| Lookup C-index | clearly above 0.5 | 0.578 | pass |
| Lookup CITL@90 | near +0.09 | +0.071 | pass |
| CS-Cox CITL@90 | <= lookup CITL (+0.0705) | +0.0488 | pass |
| CS-Cox mean `P_adopt` | near 0.525 | 0.484 | within +-0.05 |
| CS-Cox vs lookup | higher BSS and C-index | 0.163 / 0.614 vs 0.118 / 0.578 | pass |

## 7. Key findings

1. **CS-Cox beats both reference baselines on adoption probability** (BSS@90 0.163 versus 0.118 for the two-variable lookup). Most of the Brier gain comes from a few strong signals, mainly unknown sex.
2. **Its discrimination is moderate and does not depend on the easy cases** (C-index 0.614; 0.598 after removing unknown-sex and unknown-age animals).
3. **The calibration gap is mostly drift.** About 0.04 of the 0.09 drift is a change in animal mix that CS-Cox explains; about 0.05 is a change in adoption rates that intake features cannot explain.
4. **Intake features say little about timing.** For days to adoption, CS-Cox is only 6% better than the population average in MAE, and all train-fitted models predict 2 to 4 days too long, consistent with the drift.
5. **Direct regression on adopted animals is biased.** Ridge underpredicts by 5.46 days, and the diagnostic shows this comes mainly from train-label truncation. This supports the competing-risks framing for the probability, and a separate conditional-days model trained on fully followed animals for the timing.
6. **The proportional-hazards assumption fails for Owner Surrender and, later in the stay, for species.**

## 8. Limitations

- **Current data only.** The legacy data was not used; train spans about eight months of intakes, so seasonality cannot be separated from drift and the follow-up horizon is limited to 90 days.
- **Alpha selected on validation.** CS-Cox's validation metrics are slightly optimistic; the final model will be evaluated once on test.
- **IPCW assumption.** It assumes censoring is independent of the outcome. Censoring is set by the cutoff date, so this largely holds, but the drift between early and late admissions may introduce a slight bias.
- **Conditional days.** Predicted days describe time to adoption given adoption within 90 days; adoptions after day 90 are outside the scope.
- **Unresolved records.** The p99 threshold is computed on right-truncated exits, so it is somewhat low and may drop a few animals that were really still in the shelter. For the most recent admissions, "still in the shelter" cannot be told apart from a missing record; this mainly affects the test split.
- **Time floor and ties.** The 0.5-day floor affects 527 train rows (7%) and 629 validation rows.
- **Calibration.** CS-Cox over-predicts adoption in the upper deciles.
- **EDA is descriptive.** Group differences are not causal.

## 9. Next steps

| Decision | Reason |
|---|---|
| Clean and merge the legacy data, then rebuild labels, retrain and re-evaluate with the same pipeline | Short training window; seasonality and drift cannot be separated; small samples for rare categories |
| Hybrid output: CS-Cox (or its successor) for `P_adopt`, plus a conditional quantile model for days trained on fully followed adoptions (starting from the complete-follow-up Ridge) | Curve models barely improve on days; the main Ridge is biased by truncation |
| Try a non-linear or time-varying model (for example a discrete-time LightGBM) | Proportional-hazards violations; moderate C-index; small gain among known-sex animals |
| Handle drift: train the final model on train + validation, consider weighting recent data, monitor predicted versus observed adoption after deployment | About 0.05 of CITL is not explained by features |
| Complete the deferred evaluation items: drift-free skill score (validation's own CIF as null), drift-adjusted calibration, miss rate (adopted animals with `P_adopt < 0.1`), full subgroup report (species, sex, age group, intake condition, intake period) | Deferred to keep this phase in scope |
| Evaluate the final model once on test | Keep the test split independent |

## 10. Files

| Path | Content |
|---|---|
| `results/austin_current_competing/` | Rebuilt labels, sparse matrices (`X_*.npz`), fitted preprocessor, `audit.json` |
| `baseline_eda.py`, `results/baseline_v1/eda_*` | EDA script, tables and figures |
| `eval_metrics.py`, `tests/test_eval_metrics.py` | Evaluation metrics and unit tests |
| `src/data_io.py`, `src/models/*.py` | Data loading with leakage guards; lookup baseline (`B0b`), CS-Cox (`M1`), Ridge |
| `scripts/train_baselines.py` | Trains the models; writes predictions, models, alpha paths, `train_log.json` and figures |
| `scripts/run_eval.py` | Validation evaluation; writes `metrics_validation.json`, `metrics_validation_table.md`, `cs_cox_representative_animals.csv` and plots |
| `docs/figures/cs_cox_representative_curves.svg` | CS-Cox validation curve examples nearest to `P_adopt` p10/p50/p90 |
| `tests/test_eval_metrics.py`, `tests/test_models.py`, `test_guards.py`, `test_pipeline_paths.py` | 57 tests collected: 54 pass, 2 skipped, 1 known macOS temporary-path assertion failure |
