# Austin LOS and P(adopt) Report (product_v1)

This revision covers the original competing-risks baseline and the current two-output prediction contract. The test split has not been used for model selection or scoring. Generated figures and outputs are under `results/austin_los/product_v1/`.

**Evidence scope.** Training and historical validation numbers below come from the existing saved experiment; the model was not retrained during the layout/output changes. The current implementation passed 95 tests, all four component packages built successfully, and five real validation-sample predictions matched the saved curves. These checks establish implementation consistency, not prospective model performance or intervention effectiveness.

This report focuses on modeling rationale, data, experimental results and
limitations. Field definitions, null/error handling and sample instructions live
in the [Austin model input/output guide](austin_model_input_output.md).

## 0. Product framing

FurCast aims to help staff identify animals with low near-term adoption probability and consider appropriate interventions. The current prediction response exposes exactly two metrics for an animal still in shelter at day `d`:

1. **`p_adopt_next30`:** probability of adoption in the next 30 days, conditional on still being in shelter today.
2. **Estimated remaining length of stay:** median remaining time until **any exit**, including adoption and other routes. This is not mean LOS, total LOS since intake, or time specifically to adoption.

Other-exit and still-in-shelter probabilities remain internal competing-risk calculations and evaluation diagnostics; they are not public response fields. Other exits must remain in the model to account for routes that preclude adoption during this episode. Low adoption probability does not itself measure how much promotion will help.

**No priority tiers are currently assigned.** Attention/moderate/soon ranking and new/long-stay groups belong to the historical product proposal, not the current sample or default workflow.

**Prediction population and elapsed time.** `d` is the whole elapsed days since this episode's intake; repeat intakes reset the clock. The caller must establish that the animal is currently in shelter. Prediction always conditions on the actual `d`, including days before the former dashboard minimum; it does not reuse day-0 predictions for early days. Actual adoption eligibility should govern intervention eligibility, not a day-count proxy. Inputs require `0 <= d <= 60`; beyond day 60 the current 90-day grid cannot support a 30-day look-ahead, so the request is rejected rather than extrapolated or given a rule-based tier.

**Why a 30-day horizon on a 90-day grid.** Thirty days matches the cycle on which staff can act on promotion. The curve grid stops at 90 days because later parts have too little support, especially in validation. Every model look-ahead satisfies `d + 30 <= 90`. Separate diagnostic checks require at least 200 animals at risk and 50 observed events per cause in both train and validation. The 60-90 validation window fails the other-exit event gate, so day-60 evaluation is report-only, even though the input schema mathematically permits it; inference does not enforce those empirical support gates.

**Model names used in this report**

| Name in this report | Code id | Role |
|---|---|---|
| Population-average baseline | `null` | Every animal gets the overall train CIF; reference for the Brier skill score |
| Intake-type × sex-unknown lookup | `B0b` | Grouped Aalen-Johansen lookup; strongest simple reference |
| Cause-specific Cox (CS-Cox) | `M1` | **The baseline model of this phase** |
| Ridge (adopted-only) | `Ridge` | Days-only regression comparator; not a selection candidate |

Only the ordinary adopted-only Ridge is retained. The former complete-follow-up
Ridge diagnostic has been removed from current training, evaluation and the
tracked model snapshot. Historical metric references may still contain that
old diagnostic; they are not the current model inventory.
Baseline evaluation was rerun using the existing saved models after this
removal: the retained Ridge's MAE remains 14.23 days and signed error -5.46 days.
No retraining or full workflow rerun was performed.

## 1. Primer: how to read the numbers

### 1.1 The prediction problem

Each row is one shelter stay (an "episode"). From the moment an animal enters the shelter we follow it for up to 90 days and record **how** and **when** it leaves.

| Column | Meaning |
|---|---|
| `event_type = 1` | Left the shelter by **adoption** |
| `event_type = 2` | Left by **another route** (transfer, return to owner, euthanasia, death, etc.) |
| `event_type = 0` | **Censored**: we do not know the outcome (see 1.2) |
| `time` | Days from intake to the exit, or to the cutoff `C` if censored (minimum 0.5 days) |

At intake we do not know whether an animal will be adopted. A model that predicts "days to adoption" for every animal would silently assume that it will be adopted. The public outputs therefore distinguish adoption probability from median time until any exit. Historical adoption-conditional day quantiles remain research comparators only.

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

### 1.6 Conditional predictions

Once an animal has stayed `d` days, everything before day `d` is known. Conditional predictions cut each curve at day `d` and divide by `S(d)`, the probability of still being in the shelter at day `d`: the probability of adoption in the next 30 days is `[CIF_adopt(d+30) - CIF_adopt(d)] / S(d)`, and the probability of still being in the shelter is `S(d+30) / S(d)`. Under the Cox model the second equals `exp(-sum_k [L_k(d+30) - L_k(d)])`, so it depends only on the hazard accumulated over the next 30 days. These quantities need no retraining, but rely on the curve shape after day `d`, where the proportional-hazards violations in section 7 matter.

## 2. Data

### 2.1 Scope: current data only

This phase uses only the Austin "current" dataset (intakes from 2025-05-05 to 2026-10-11). The legacy Austin data was **not** used. This limits the analysis in several ways:

- **Short training window.** Train covers about eight months of intakes (May to December 2025), less than a full seasonal cycle. Seasonal effects and the drift seen in section 3.3 cannot be separated.
- **Short follow-up.** Maximum follow-up is about 238 days in train, 175 in validation and 102 in test, which forces the 90-day prediction horizon.
- **Small samples for rare categories.** 128 of 156 breed levels are pooled into an "infrequent" column.

Next phase: clean the legacy data, harmonise its schema with the current data (category labels, intake-condition coding, outcome mapping), apply the same cohort rules and cutoff-based censoring, and retrain and re-evaluate with the same pipeline (section 10).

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

### 2.3 Landmark cohorts and data gates

For IPCW landmark evaluation, retain `time > d` and shift the episode clock by `-d`. The sample and complete-window evaluator also retain censored rows observed exactly through `d`, while excluding exits at `d`. The day-0, 30 and 60 support counts (train / validation) are respectively 7,398 / 5,755, 2,270 / 881 and 939 / 344. The 0-30 and 30-60 windows pass the event gates; 60-90 fails in validation with 24 other exits. The early other-exit diagnostic selected day 12 under the historical 1.5x rule, but this no longer changes the public conditioning day or creates tiers. Support and early-exit checks remain diagnostics, not a certification of all mathematically valid prediction windows.

## 3. EDA (training split only)

Train drives EDA conclusions below. Validation is used only for evaluation and distribution comparison. Numbers come from `results/austin_los/product_v1/eda_a*.csv`; figures are in `results/austin_los/product_v1/figures/`.

### 3.1 Decision-relevant cohort facts

Train has 7,398 episodes: 3,862 adoptions, 2,974 other exits and 562 censored. The median observed time is 25.1 days for adoption and 4.1 days for other exits. Unknown sex is a strong at-intake marker for other exit (train `CIF_other(90)=0.974`), but these cases are not the primary target for promotion ranking.

### 3.2 Conditional 30-day outcomes

The table gives historical mean M1 predictions and validation Aalen-Johansen outcomes for the landmark risk set. All listed conditional curves use the indicated day; the current product no longer substitutes intake predictions before day 12. Other/still values are internal diagnostics only.

| Landmark | Predicted adopt / other / still | Observed adopt / other / still |
|---:|---|---|
| 0 | 0.281 / 0.409 / 0.311 | 0.315 / 0.479 / 0.207 |
| 7 | 0.394 / 0.191 / 0.414 | 0.471 / 0.195 / 0.334 |
| 14 | 0.397 / 0.133 / 0.470 | 0.465 / 0.118 / 0.417 |
| 30 | 0.447 / 0.105 / 0.458 | 0.394 / 0.066 / 0.540 |

### 3.3 Early exits and drift

The train daily other-exit hazard is highest on day 0 (8.8%), falls to about 2.0% on day 7, and first reaches the historical 1.5x day-14-to-30 threshold on day 12. This describes early exit patterns; it does not establish individual adoption availability or override the actual prediction day. The 95% exact-binomial intervals and cumulative share are shown below.

![Train daily other-exit hazard and cumulative share](../results/austin_los/product_v1/figures/early_exit_hazard.png)

Validation `CIF_adopt(90)` is 0.435 versus 0.525 in train, while `CIF_other(90)` is 0.501 versus 0.404. Intake-condition missingness is about 83%; rare breed/color levels are pooled. Detailed EDA tables remain under `results/austin_los/product_v1/eda_*.csv`.

## 4. Models

All models are trained on train only. Validation is used for alpha selection (CS-Cox only) and evaluation. Random seed 42.

### 4.1 Reference baselines

- **Population-average baseline:** every animal gets the overall train Aalen-Johansen CIF. It is the null model in the Brier skill score.
- **Intake-type × sex-unknown lookup:** an Aalen-Johansen CIF for each `intake_type × (sex = Unknown)` group with at least 50 training animals; smaller groups fall back to the `intake_type` curve and then to the overall curve. Validation animals served by full group / fallback / overall: 5,632 / 38 / 85. It uses the two strongest EDA signals and is the hardest simple rule to beat.

### 4.2 Cause-specific Cox (CS-Cox)

Two elastic-net Cox models (`CoxnetSurvivalAnalysis`, `l1_ratio = 0.1`), one for adoption and one for other exit. In each model the other cause and true censoring are treated as censored. Regularisation is needed because the one-hot columns of each category are collinear.

- **Tuning:** for each model, alpha is chosen on validation by IPCW C-index among the alphas on the fitted path, taking the strongest alpha within 0.002 of the best. Adoption: alpha = 0.00159 (path index 61 of 93, C-index 0.6275, best 0.6294, 73 non-zero coefficients). Other exit: alpha = 0.00222 (index 66 of 98, C-index 0.6264, best 0.6282, 76 non-zero). Neither is at the end of the path.
- **Combining into curves:** for each animal the two cumulative hazards `L_adopt(t)` and `L_other(t)` are evaluated on the daily grid. Within each day the hazard is treated as constant: the probability of leaving that day is `S(t-1) * (1 - exp(-dL))` with `dL = dL_adopt + dL_other`, and it is split between the two causes in proportion to `dL_k / dL`. Accumulating these gives `CIF_adopt`, `CIF_other` and `S(t)`, which add to 1 exactly. The simpler first-order rule `S(t-1) * dL_k` produced `CIF_other` values above 1 (up to 2.56 for unknown-sex animals with no recorded age), whose cumulative hazard jumps by more than 1 in a single day.

### 4.3 From curves to shelter outputs

Models return curves on intake days 0..90. At the actual elapsed day `d`, the public adoption probability is:

```text
p_adopt_next30 = [CIF_adopt(d+30) - CIF_adopt(d)] / S(d)
```

Median remaining stay is the first whole `s` with `S(d+s)/S(d) <= 0.5`. Conditioning changes the future distribution, so subtracting elapsed days from an intake-time median is not equivalent. If the median is not reached by intake day 90, only a lower bound can be inferred; the model does not extrapolate beyond its grid. This duration includes all exit routes and must not be interpreted as time specifically to adoption.

### 4.4 Ridge (adopted-only) comparator

Ridge regression on `log(1 + time)`, using only the 3,862 train animals with `event_type == 1` and the same 86 features. Alpha is chosen by 5-fold `GroupKFold` grouped on `animal_id` (so repeat intakes of one animal never sit on both sides of a fold), scored by MAE on the log scale; alpha = 10 (not a candidate endpoint), refit on all adopted training rows. Predictions are `expm1` of the fitted value, not clipped; on validation they range from 3.61 to 76.76 days (median 22.27).

It represents the direct regression approach: ignore censoring and competing exits and answer only "if adopted, how many days?". It cannot estimate adoption probability and is not a model-selection candidate.

## 5. Evaluation design (validation only)

- **Landmark IPCW evaluation:** at each `d`, retain `time > d` in train and validation, shift time by `-d`, and re-estimate validation censoring KM `G`; report adoption/still Brier, adoption C-index (`p_adopt_next30`), any-exit C-index (`1-p_still_next30`), BSS and adopt/still CITL. C-index confidence intervals use 200 validation animal-cluster bootstrap replicates; train remains fixed.
- **Complete-window diagnostic:** the current `evaluate_product_outputs` conditions on each actual landmark, exports the three internal probabilities with observation status (not tier), and scores fully observed next-window outcomes. Its scores are not interchangeable with IPCW scores on the full landmark cohort.
- **Historical tier/snapshot evaluation only:** the previous proposal ranked by still-in-shelter probability and evaluated weekly retrospective lists. That code and old artifacts remain for reproducibility, but the default workflow no longer calls the tier/snapshot step. Those findings do not validate a current adoption-probability tier policy.

- **IPCW competing-risks Brier score** at days 30, 60, 90 (lower is better). Animals censored before `t` get weight 0; the others are weighted by the inverse probability of not having been censored. The censoring distribution `G` is a Kaplan-Meier estimate on validation; at tied times, animals that truly left leave the censoring risk set first. `G` is floored at 0.05.
- **Brier skill score (BSS)** = 1 - Brier(model) / Brier(population-average baseline). 0 means no better than the population average.
- **Calibration** at day 90: deciles of predicted `CIF_adopt(90)` versus the observed Aalen-Johansen CIF per decile (bins under 30 animals flagged), and **CITL** = mean prediction minus overall observed CIF (positive means over-prediction).
- **C-index:** IPCW concordance for adoption up to day 90 (`sksurv.metrics.concordance_index_ipcw`), with `CIF_adopt(90)` as the risk score. It is a cause-specific approximation, and by library design it estimates censoring from the train labels, unlike the Brier score. A **robust C-index** repeats it after removing animals with unknown sex or unknown age (779 removed: 663 unknown sex, 335 unknown age, 219 both; 4,976 kept, of which 2,027 adopted within 90 days).
- **Days error:** scored only on validation animals admitted on or before 2026-04-02 (90 days before the validation cutoff, so every one had a full 90 days of follow-up) and adopted within 90 days: 1,001 of the 2,172 fully followed animals. Later admissions are excluded because their adopted subset is cut short by the cutoff and favours quick adoptions. Signed error = predicted minus actual (negative = too short); coverage = share of actual days inside the predicted 25th-75th percentile range. All four scored models (population average, lookup, CS-Cox and Ridge) have `n=1,001` and `n_nan_dropped=0`; none of these animals were omitted for `P_adopt < 0.1`.
- **IPCW weights:** G(30) = 0.741, G(60) = 0.537, G(90) = 0.354; the floor was never applied and the largest weight at day 90 is about 2.8. Day-90 metrics rest on the roughly 35% of validation animals followed for 90 days.
- **Subgroup check:** intake-type Brier scores reuse the overall `G`; their size-weighted sum equals the overall Brier@90 to 1e-12, which `run_eval.py` asserts.

## 6. Landmark validation and historical tier analysis

For the current adoption-focused product, adoption Brier/calibration and adoption C-index are the directly relevant probability and ranking measures. Any-exit metrics remain secondary diagnostics; they describe a different target. The following saved IPCW landmark results are historical validation evidence, not a fresh training run. Day 60 remains report-only because the validation 60-90 event gate fails.

| Landmark | Model | `n` | Brier adopt / still | Adoption C-index (95% CI) | Any-exit C-index (95% CI) | CITL adopt / still |
|---:|---|---:|---|---|---|---|
| 0 | Population average | 5,755 | 0.216 / 0.178 | 0.500 (0.500-0.500) | 0.500 (0.500-0.500) | -0.013 / +0.120 |
| 0 | Lookup | 5,755 | 0.198 / 0.174 | 0.616 (0.604-0.630) | 0.556 (0.546-0.564) | -0.018 / +0.108 |
| 0 | CS-Cox | 5,755 | 0.194 / 0.171 | 0.629 (0.617-0.642) | 0.592 (0.584-0.603) | -0.034 / +0.104 |
| 14 | Population average | 1,745 | 0.250 / 0.245 | 0.500 (0.500-0.500) | 0.500 (0.500-0.500) | -0.036 / +0.044 |
| 14 | Lookup | 1,745 | 0.242 / 0.243 | 0.548 (0.526-0.564) | 0.534 (0.515-0.554) | -0.046 / +0.054 |
| 14 | CS-Cox | 1,745 | 0.236 / 0.244 | 0.580 (0.562-0.602) | 0.527 (0.509-0.544) | -0.068 / +0.053 |
| 30 | Population average | 881 | 0.247 / 0.258 | 0.500 (0.500-0.500) | 0.500 (0.500-0.500) | +0.090 / -0.097 |
| 30 | Lookup | 881 | 0.232 / 0.250 | 0.565 (0.532-0.595) | 0.546 (0.512-0.576) | +0.060 / -0.069 |
| 30 | CS-Cox | 881 | 0.228 / 0.249 | 0.588 (0.557-0.617) | 0.552 (0.526-0.582) | +0.053 / -0.082 |
| 60 | Population average (report-only) | 344 | 0.237 / 0.251 | 0.500 (0.500-0.500) | 0.500 (0.500-0.500) | +0.102 / -0.079 |
| 60 | Lookup (report-only) | 344 | 0.225 / 0.244 | 0.582 (0.535-0.623) | 0.566 (0.521-0.610) | +0.038 / -0.016 |
| 60 | CS-Cox (report-only) | 344 | 0.222 / 0.243 | 0.609 (0.552-0.664) | 0.596 (0.543-0.642) | +0.065 / -0.065 |

**Historical policy, not current output:** at d=14, M1 observed `S(30)` was 0.478 / 0.452 / 0.391 for the former attention / moderate / soon groups. At d=30 it was 0.646 / 0.570 / 0.501. Intervals overlap; these descriptive still-probability groups neither establish statistically separated tiers nor validate an adoption-probability policy.

On the 13 weekly snapshots, active lists range from 537 to 730 animals; `d>60` is 21.7%-31.1% of each list (26.7% on average). This sizeable fraction illustrates the snapshot length bias. Detailed metrics and intervals are in `landmark_metrics.csv`, `tier_calibration.csv` and `snapshot_tiers.csv`; C-index and tier plots are in `results/austin_los/product_v1/figures/`.

## 7. At-intake results

### 7.1 Main results

| Model | Brier@30 | Brier@60 | Brier@90 | BSS@90 | C-index | C-index (robust) | CITL@90 |
|---|---|---|---|---|---|---|---|
| Population-average baseline | 0.216 | 0.243 | 0.254 | 0.000 | 0.500 | 0.500 | +0.090 |
| Intake-type × sex-unknown lookup | 0.198 | 0.217 | 0.224 | 0.118 | 0.578 | 0.561 | +0.071 |
| CS-Cox | **0.194** | **0.207** | **0.212** | **0.163** | 0.614 | **0.598** | +0.049 |

| Model | Days n | Missed (`n_nan_dropped`) | Days MAE | Days MedAE | Signed error | Interval coverage |
|---|---:|---:|---:|---:|---:|---:|
| Population-average baseline | 1,001 | 0 | 17.32 | 17.59 | +4.08 | 0.425 |
| Intake-type × sex-unknown lookup | 1,001 | 0 | 16.34 | 15.78 | +2.69 | 0.425 |
| CS-Cox | 1,001 | 0 | 16.28 | 15.13 | +3.52 | 0.427 |
| Ridge (adopted-only) | 1,001 | 0 | 14.23 | 9.66 | -5.46 | — |

CS-Cox is the strongest model in the original three-model comparison on the headline at-intake probability metrics.

### 7.2 Calibration and drift

The population-average baseline's CITL of +0.090 equals the train-versus-validation drift found in the EDA (0.525 versus 0.435), so a positive CITL alone is not a bug. CITL falls as models use more covariates (+0.090, +0.071, +0.049). CS-Cox's mean prediction is 0.484 rather than 0.525 because the validation population contains more low-adoption animals (for example unknown sex: 11.5% of validation versus 8.6% of train), which the covariates pick up. Roughly 0.04 of the drift is therefore a change in animal mix that CS-Cox explains, and the remaining 0.05 is a change in adoption rates for similar animals that intake features cannot explain. CS-Cox still over-predicts in the upper deciles (predicted 0.61-0.74 against observed 0.54-0.69). Plot: `results/austin_los/product_v1/figures/calibration_M1_t90.png`.

### 7.3 Where the gains come from

| Brier@90 | Population average | Lookup | CS-Cox |
|---|---|---|---|
| Unknown sex (663 animals) | 0.271 | 0.041 | 0.010 |
| Known sex (5,092 animals) | 0.252 | 0.248 | 0.239 |

Most of the Brier improvement over the population average comes from recognising unknown-sex animals, which are nearly always other exits. Among known-sex animals the lookup barely improves on the population average (skill about 0.02) and CS-Cox modestly (about 0.05).

Ranking ability is a different picture: removing unknown-sex and unknown-age animals lowers CS-Cox's C-index only from 0.614 to 0.598, still above the lookup's 0.561. So CS-Cox's discrimination does not mainly come from these easy cases, and its other features (age, breed, intake condition) do rank ordinary animals. That discrimination is moderate overall (about 0.60).

### 7.4 Days to adoption and the Ridge comparator

The days predictions of the curve models are only slightly better than the population average (CS-Cox MAE 16.28 versus 17.32), and all of them predict too long by 2.7 to 4.1 days, consistent with the drift towards fewer late adoptions in 2026.

Ridge has the lowest MAE but underpredicts by 5.46 days on average. On the evaluation subset its predicted p25/p50/p75 are 11.46/15.58/18.61 days against actual 6.12/12.08/30.10: its predictions are compressed towards short stays. On a right-skewed duration distribution, consistently guessing short lowers MAE, so the low MAE does not mean better predictions; for slow-track planning, under-predicting the stay is the harmful direction. The bias varies by intake type:

| Intake type (n) | Ridge signed error | CS-Cox signed error |
|---|---|---|
| ACO - Impound (222) | -9.39 | +0.13 |
| Stray (254) | -7.28 | +0.63 |
| Owner Surrender (222) | -5.57 | +5.84 |
| Community Animal - Program (255) | +0.05 | +7.16 |

**Interpretation and scope.** Only the ordinary adopted-only Ridge remains as
the direct-regression research comparator. Recent training admissions have
less opportunity for long adoptions to be observed, so fitting only observed
adoptions can bias its labels toward short durations. Its lower adopted-only
MAE does not establish that it is a better product model: it supplies neither
adoption probability nor median remaining time until any exit. No alternative
Ridge variant is selected or retained in the current workflow.

### 7.5 CS-Cox coefficients and proportional-hazards check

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

Proportional-hazards check (`results/austin_los/product_v1/figures/ph_check_*.png`, log(-log S) against log t for adoption):

- **intake_type:** most types are roughly parallel, but Owner Surrender starts far higher (adopted much faster early) and converges towards the others after about day 50, so the assumption does not hold for it.
- **species:** cats and dogs overlap for about 20 days and then diverge, with cats having the higher adoption hazard later.

No correction was made in this phase; the time-varying or non-linear model remains a next step.

### 7.6 Result checks

| Check | Expected | Observed | Status |
|---|---|---|---|
| Subgroup Brier sums to overall | exact | exact (1e-12) | pass |
| Lookup BSS@90 | > 0 | 0.118 | pass |
| Lookup C-index | clearly above 0.5 | 0.578 | pass |
| Lookup CITL@90 | near +0.09 | +0.071 | pass |
| CS-Cox CITL@90 | <= lookup CITL (+0.0705) | +0.0488 | pass |
| CS-Cox mean `P_adopt` | near 0.525 | 0.484 | within +-0.05 |
| CS-Cox vs lookup | higher BSS and C-index | 0.163 / 0.614 vs 0.118 / 0.578 | pass |

## 8. Key findings

1. **Current outputs are adoption probability and median remaining stay only.** No tiers are assigned, and other/still probabilities are internal diagnostics.
2. **Adoption ranking is modest, not decisive.** Historical CS-Cox adoption C-index is 0.580 at d=14 and 0.588 at d=30; calibration and uncertainty matter when communicating individual probabilities.
3. **At-intake gains are concentrated in unknown-sex cases.** Such cases often exit by other routes; aggregate probability improvements do not imply equally strong promotion targeting among currently adoptable animals.
4. **Remaining stay measures any exit, not adoption.** Adopted-only MAE results do not validate the current median remaining any-exit estimate; dedicated censored-duration evaluation is still needed.
5. **Prediction uses actual elapsed time.** Day-0 medians minus elapsed days are not a replacement for conditioning on current survival.
6. **No intervention effect is estimated.** Low adoption probability may motivate staff review but does not show that a particular intervention will improve the outcome.

## 9. Limitations

- **Current data only.** The legacy data was not used; train spans about eight months of intakes, so seasonality cannot be separated from drift and the follow-up horizon is limited to 90 days.
- **Alpha selected on validation.** CS-Cox's validation metrics are slightly optimistic; the final model will be evaluated once on test.
- **IPCW assumption.** It assumes censoring is independent of the outcome. Censoring is set by the cutoff date, so this largely holds, but the drift between early and late admissions may introduce a slight bias.
- **Different duration targets.** Historical `days_q50` describes adoption time conditional on adoption within 90 days. The current public duration is median remaining time until any exit; the historical adopted-only errors cannot be reused as its accuracy claim.
- **Unresolved records.** The p99 threshold is computed on right-truncated exits, so it is somewhat low and may drop a few animals that were really still in the shelter. For the most recent admissions, "still in the shelter" cannot be told apart from a missing record; this mainly affects the test split.
- **Time floor and ties.** The 0.5-day floor affects 527 train rows (7%) and 629 validation rows.
- **Calibration.** CS-Cox over-predicts adoption in the upper deciles.
- **EDA is descriptive.** Group differences are not causal.
- **No 30-day prediction after day 60.** The request is rejected beyond the supported grid; median remaining times beyond day 90 are lower-bound outputs, not extrapolations.
- **Availability is external.** The caller must establish in-shelter status and staff must assess adoption eligibility. Historical 7-/12-day proxies do not establish eligibility, and no longer override the prediction day.
- **Historical snapshot range.** Excluding animals crossing split boundaries under-represents long stays; retrospective tier findings are not a prospective deployment test.

## 10. Next steps

| Decision | Reason |
|---|---|
| Clean and merge the legacy data, then rebuild labels, retrain and re-evaluate with the same pipeline | Short training window; seasonality and drift cannot be separated; small samples for rare categories |
| Evaluate the public median remaining any-exit estimate separately before considering another duration model | Adopted-only day errors concern a different target; preserve the distinction between remaining stay and time to adoption |
| Try a non-linear or time-varying model (for example a discrete-time LightGBM) | Proportional-hazards violations; moderate C-index; small gain among known-sex animals |
| Handle drift: train the final model on train + validation, consider weighting recent data, monitor predicted versus observed adoption after deployment | About 0.05 of CITL is not explained by features |
| Complete the deferred evaluation items: drift-free skill score (validation's own CIF as null), drift-adjusted calibration, miss rate (adopted animals with `P_adopt < 0.1`), full subgroup report (species, sex, age group, intake condition, intake period) | Deferred to keep this phase in scope |
| Evaluate the final model once on test | Keep the test split independent |
| Record adoption availability and evaluate among the intended intervention population | Do not substitute historical day proxies for actual eligibility |
| Merge legacy data and extend the curve grid toward 180 days | Enable longer-stay prediction only when later windows meet support gates |

## 11. Evidence and implementation references

| Path | Content |
|---|---|
| `results/austin_los/austin_current_competing/` | Rebuilt labels, sparse matrices (`X_*.npz`), fitted preprocessor, `audit.json` |
| `src/data-processor/austin_los/` | Austin label construction and train-only preprocessing |
| `src/model-training/austin_los/` | EDA, metrics, models, training/evaluation scripts and model-specific configuration |
| `results/austin_los/product_v1/curves/` | Validation curves for population average, lookup and CS-Cox on days 0..90 |
| `results/austin_los/product_v1/window_support.csv`, `early_exit_hazard.csv`, `decisions.json` | Support gate and measured dashboard boundaries |
| `results/austin_los/product_v1/validation_landmark_outputs.csv`, `validation_landmark_metrics.csv` | Internal conditional outputs with observation status, and complete-window validation scores; no tier |
| `results/austin_los/product_v1/landmark_metrics.csv` | IPCW landmark metrics |
| `results/austin_los/product_v1/tier_calibration.csv`, `snapshot_tiers.csv` | Historical tier artifacts only; not regenerated by the current workflow |
| `results/austin_los/product_v1/run_log.json` | Config, git commit/dirty state, Python/dependency versions, status and duration for each pipeline step |

For reproduction commands, see section 12 and the
[workflow README](../src/ml-workflow/austin_los/README.md).
For inference integration and the verified sample, see the
[Austin model input/output guide](austin_model_input_output.md).
Existing run logs and historical tier artifacts must not be interpreted as
evidence that the revised full workflow was rerun.

## 12. Training and reproduction

All Austin stages share one Python 3.12 environment and one `uv.lock` under
`src/model-training/austin_los/`; no root workspace is required. Other models
can maintain their own environments without changing Austin's dependency lock.
Other Austin directories retain packaging manifests for local imports, but
do not maintain separate locks or virtual environments.
The training project lives at `src/model-training/austin_los/` and maps its
flat source directory to the `los_cox` import package. Its local editable
dependency is `src/data-processor/austin_los/` (`los_cox_data`). Deployment
depends on training, not the reverse; workflow depends on deployment.
Keep this relative source layout when copying projects into an image.
The training project's default `dev` group installs deployment, workflow,
pytest and DVC/GCS for the shared all-stage environment; keep it enabled.

From the repository root:

```bash
uv sync --locked --project src/model-training/austin_los
uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.train_baselines
uv run --locked --project src/model-training/austin_los \
  python -m pytest src/model-training/austin_los/tests
```

Training starts from frozen prepared data, not raw ingestion. It fits Lookup,
CS-Cox and the ordinary adopted-only Ridge, and evaluates on validation.
The training command writes models and validation artifacts into
`results/austin_los/product_v1/`; use a separate `FURCAST_ROOT` containing a copy
of the prepared data when testing without overwriting an approved snapshot.
Test data is not used for fitting or alpha selection.

Training source responsibilities:

- `models/`: model implementations.
- `scripts/`: training, evaluation and support diagnostics.
- `configs/product_v1.yaml`: default packaged configuration.
- `reference/`: historical committed metric references.
- `tests/`: training, curve, artifact-loading and landmark regressions.

`FURCAST_ROOT` overrides data/output roots, not the packaged configuration.
`--config` accepts an explicit config path; relative config paths are rooted at
the project-data root. Historical trusted joblib files are loaded via
`los_cox.artifacts.load_artifact`, which temporarily maps old module paths and
removes those aliases after loading. New training serializes namespaced classes.

For a full prepared-data workflow, use the same Austin environment:

```bash
uv sync --locked --project src/model-training/austin_los
uv run --locked --project src/model-training/austin_los \
  python -m los_cox_workflow.run_product_v1
```

These commands do not build a container or download data automatically.
Sample inference and artifact retrieval instructions are maintained only in the
[input/output guide](austin_model_input_output.md).
