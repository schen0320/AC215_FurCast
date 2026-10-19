# FurCast Austin: Competing-Risks Baseline and Shelter Outputs (product_v1)

This report covers the original competing-risks baseline and the shelter-facing outputs derived from the same curves. The test split has not been used. All generated figures and phase outputs are under `results/product_v1/`.

## 0. Product framing

FurCast's dashboard answers one question each day: among the animals in the shelter today, which ones are likely to stay long and should get promotion first? The baseline models predict outcomes from intake, so this section defines how their curves are turned into daily, shelter-facing quantities. For an animal that has been in the shelter for `d` days, we report the probability that it is adopted within the next 30 days, the probability that it is still in the shelter 30 days from now, and the median remaining stay. Animals are ranked by the second quantity, because promotion is meant for animals that would otherwise stay, not for animals that will leave by another route.

**Who is ranked.** `d` is the number of whole elapsed days at prediction time (`floor(prediction_time - intake_datetime)`), calculated per episode; repeat intakes reset to day 0. The product proposal uses `d < 7` for the intake workflow rather than ranking. During the first days many animals may not yet be available for adoption (stray hold, intake exam, surgery), so promotion cannot act on them; these animals still receive at-intake outputs to improve photos and profiles from day one. Seven days is a business proxy for availability, not an observed availability flag. The daily hazard diagnostic selected day 12 under the predeclared 1.5x rule, so current generated tiers use **effective `d_min=12`**; days 7-11 remain `new` in the current results. Once actual availability status is recorded, it should replace either day proxy. Animals with `d > 60` are flagged as long stays by rule: they are already slow-track, and the 90-day curve cannot support a 30-day look-ahead beyond day 60.

**Why a 30-day horizon on a 90-day grid.** Thirty days matches the cycle on which staff can act on promotion. The curve grid stops at 90 days because later parts have too little support, especially in validation. Every model look-ahead satisfies `d + 30 <= 90`; window support is checked against at least 200 animals at risk and 50 observed events per cause in both train and validation. The 60-90 validation window fails the other-exit event gate, so day 60 is report-only.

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

### 1.6 Conditional predictions

Once an animal has stayed `d` days, everything before day `d` is known. Conditional predictions cut each curve at day `d` and divide by `S(d)`, the probability of still being in the shelter at day `d`: the probability of adoption in the next 30 days is `[CIF_adopt(d+30) - CIF_adopt(d)] / S(d)`, and the probability of still being in the shelter is `S(d+30) / S(d)`. Under the Cox model the second equals `exp(-sum_k [L_k(d+30) - L_k(d)])`, so it depends only on the hazard accumulated over the next 30 days. These quantities need no retraining, but rely on the curve shape after day `d`, where the proportional-hazards violations in section 7 matter.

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

### 2.3 Landmark cohorts and data gates

For each validation landmark, the landmark risk set contains rows with `time > d`; times are shifted to `time-d` in both train and validation for the conditional evaluation. Tier and snapshot calibration use the same episode clock, and snapshots select the latest active eligible episode per animal. The day-0, 30 and 60 support counts (train / validation) are respectively 7,398 / 5,755, 2,270 / 881 and 939 / 344. The 0-30 and 30-60 windows pass the event gates; 60-90 fails in validation with 24 other exits. The early other-exit hazard has a 14-30 day mean of 0.00577; its 1.5x threshold is 0.00866 and the first qualifying day is 12. Therefore the measured current `d_min` is 12, not the 7-day business proposal. Details are in `results/product_v1/window_support.csv` and `results/product_v1/decisions.json`.

## 3. EDA (training split only)

Train drives EDA conclusions below. Validation is used only for evaluation and distribution comparison. Numbers come from `results/product_v1/eda_a*.csv`; figures are in `results/product_v1/figures/`.

### 3.1 Decision-relevant cohort facts

Train has 7,398 episodes: 3,862 adoptions, 2,974 other exits and 562 censored. The median observed time is 25.1 days for adoption and 4.1 days for other exits. Unknown sex is a strong at-intake marker for other exit (train `CIF_other(90)=0.974`), but these cases are not the primary target for promotion ranking.

### 3.2 Conditional 30-day outcomes

The table gives mean M1 predictions and validation Aalen-Johansen outcomes for the complete risk set at each landmark. Day 7 is included as an analytic landmark; the product uses intake predictions before effective d_min=12.

| Landmark | Predicted adopt / other / still | Observed adopt / other / still |
|---:|---|---|
| 0 | 0.281 / 0.409 / 0.311 | 0.315 / 0.479 / 0.207 |
| 7 | 0.394 / 0.191 / 0.414 | 0.471 / 0.195 / 0.334 |
| 14 | 0.397 / 0.133 / 0.470 | 0.465 / 0.118 / 0.417 |
| 30 | 0.447 / 0.105 / 0.458 | 0.394 / 0.066 / 0.540 |

### 3.3 Early exits and drift

The train daily other-exit hazard is highest on day 0 (8.8%), falls to about 2.0% on day 7, and first reaches the predeclared 1.5x day-14-to-30 threshold on day 12. This is why the measured `d_min` differs from the 7-day product proposal. The 95% exact-binomial intervals and cumulative share are shown below.

![Train daily other-exit hazard and cumulative share](../results/product_v1/figures/early_exit_hazard.png)

Validation `CIF_adopt(90)` is 0.435 versus 0.525 in train, while `CIF_other(90)` is 0.501 versus 0.404. Intake-condition missingness is about 83%; rare breed/color levels are pooled. Detailed EDA tables remain under `results/product_v1/eda_*.csv`.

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

At intake, all models return curves on days 0..90. For an eligible animal at landmark `d`, cut the curves at `d` and normalize by `S(d)` to report `p_adopt_next30`, `p_other_next30`, and `p_still_next30`. `median_remaining` is the first `s` for which `S(d+s)/S(d) <= 0.5`; if not reached by day 90, report `(90-d)+` and set `remaining_censored=true`. If `d < d_min`, reuse intake predictions; if `d > 60`, return the rule-based `long_stay` flag rather than extrapolate.

For ranking, attention is the highest 15% of `p_still_next30` among animals confirmed in the landmark risk set, moderate the next 20%, and soon the remaining 65%. The threshold is computed per model and landmark. The intake-only adoption-day quantiles remain available to the intake workflow when `P_adopt(90) >= 0.1`; they are not a substitute for conditional remaining stay after day `d`.

**Examples at day 14.** These validation animals are examples near each tier's median `p_still_next30`; probabilities and remaining stay are conditional on being in shelter at day 14.

| M1 tier | Species / intake type / sex | Age (days) | Condition | `p_adopt_next30` | `p_other_next30` | `p_still_next30` | Median remaining |
|---|---|---:|---|---:|---:|---:|---:|
| attention | Dog / Stray / Male | 3,653 | Missing | 0.263 | 0.110 | 0.628 | 45 days |
| moderate | Cat / ACO - Impound / Male | 1,461 | Injured | 0.239 | 0.233 | 0.528 | 34 days |
| soon | Cat / Stray / Male | 43 | Normal | 0.501 | 0.072 | 0.428 | 26 days |

### 4.4 Ridge (adopted-only) comparator

Ridge regression on `log(1 + time)`, using only the 3,862 train animals with `event_type == 1` and the same 86 features. Alpha is chosen by 5-fold `GroupKFold` grouped on `animal_id` (so repeat intakes of one animal never sit on both sides of a fold), scored by MAE on the log scale; alpha = 10 (not a candidate endpoint), refit on all adopted training rows. Predictions are `expm1` of the fitted value, not clipped; on validation they range from 3.61 to 76.76 days (median 22.27).

It represents the direct regression approach: ignore censoring and competing exits and answer only "if adopted, how many days?". It cannot estimate adoption probability and is not a model-selection candidate.

## 5. Evaluation design (validation only)

- **Landmark IPCW evaluation:** at each `d`, retain `time > d` in train and validation, shift time by `-d`, and re-estimate validation censoring KM `G`; report adoption/still Brier, adoption C-index (`p_adopt_next30`), any-exit C-index (`1-p_still_next30`), BSS and adopt/still CITL. C-index confidence intervals use 200 validation animal-cluster bootstrap replicates; train remains fixed.
- **Tier calibration:** at `d=7,14,30`, calculate AJ observed adoption, other-exit and still probabilities on the prediction population, with animal-cluster bootstrap CIs. Day 7 uses the intake prediction under the effective `d_min=12`; d=14/30 use conditional predictions. Check point-estimate order `S_attention > S_moderate > S_soon`.
- **Snapshot evaluation:** weekly Mondays 2026-03-02 through 2026-05-25; choose the latest active eligible episode for each animal, use known outcomes up to 30 days, and cluster-bootstrap AJ intervals with 1,000 replicates. Report new, tiered and rule-based long-stay groups separately. Snapshot prevalence is length-biased and is not a prospective deployment test.

- **IPCW competing-risks Brier score** at days 30, 60, 90 (lower is better). Animals censored before `t` get weight 0; the others are weighted by the inverse probability of not having been censored. The censoring distribution `G` is a Kaplan-Meier estimate on validation; at tied times, animals that truly left leave the censoring risk set first. `G` is floored at 0.05.
- **Brier skill score (BSS)** = 1 - Brier(model) / Brier(population-average baseline). 0 means no better than the population average.
- **Calibration** at day 90: deciles of predicted `CIF_adopt(90)` versus the observed Aalen-Johansen CIF per decile (bins under 30 animals flagged), and **CITL** = mean prediction minus overall observed CIF (positive means over-prediction).
- **C-index:** IPCW concordance for adoption up to day 90 (`sksurv.metrics.concordance_index_ipcw`), with `CIF_adopt(90)` as the risk score. It is a cause-specific approximation, and by library design it estimates censoring from the train labels, unlike the Brier score. A **robust C-index** repeats it after removing animals with unknown sex or unknown age (779 removed: 663 unknown sex, 335 unknown age, 219 both; 4,976 kept, of which 2,027 adopted within 90 days).
- **Days error:** scored only on validation animals admitted on or before 2026-04-02 (90 days before the validation cutoff, so every one had a full 90 days of follow-up) and adopted within 90 days: 1,001 of the 2,172 fully followed animals. Later admissions are excluded because their adopted subset is cut short by the cutoff and favours quick adoptions. Signed error = predicted minus actual (negative = too short); coverage = share of actual days inside the predicted 25th-75th percentile range. All four scored models (population average, lookup, CS-Cox and Ridge) have `n=1,001` and `n_nan_dropped=0`; none of these animals were omitted for `P_adopt < 0.1`.
- **IPCW weights:** G(30) = 0.741, G(60) = 0.537, G(90) = 0.354; the floor was never applied and the largest weight at day 90 is about 2.8. Day-90 metrics rest on the roughly 35% of validation animals followed for 90 days.
- **Subgroup check:** intake-type Brier scores reuse the overall `G`; their size-weighted sum equals the overall Brier@90 to 1e-12, which `run_eval.py` asserts.

## 6. Main results: landmark and tiers

The dashboard's ranking target is whether an animal remains in shelter, so the any-exit C-index is the primary ranking measure. At d=14 and d=30, the original three curves can be compared on the same complete landmark cohorts. Day 60 is report-only because the validation 60-90 event gate fails.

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

At d=14, M1 observed `S(30)` is 0.478 / 0.452 / 0.391 for attention / moderate / soon, an 8.7-point attention-to-soon difference. At d=30 it is 0.646 / 0.570 / 0.501, a 14.5-point difference. Both point-estimate orders pass; intervals overlap, so this does not establish statistically separated tiers.

On the 13 weekly snapshots, active lists range from 537 to 730 animals; `d>60` is 21.7%-31.1% of each list (26.7% on average). This sizeable fraction illustrates the snapshot length bias. Detailed metrics and intervals are in `landmark_metrics.csv`, `tier_calibration.csv` and `snapshot_tiers.csv`; C-index and tier plots are in `results/product_v1/figures/`.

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

The population-average baseline's CITL of +0.090 equals the train-versus-validation drift found in the EDA (0.525 versus 0.435), so a positive CITL alone is not a bug. CITL falls as models use more covariates (+0.090, +0.071, +0.049). CS-Cox's mean prediction is 0.484 rather than 0.525 because the validation population contains more low-adoption animals (for example unknown sex: 11.5% of validation versus 8.6% of train), which the covariates pick up. Roughly 0.04 of the drift is therefore a change in animal mix that CS-Cox explains, and the remaining 0.05 is a change in adoption rates for similar animals that intake features cannot explain. CS-Cox still over-predicts in the upper deciles (predicted 0.61-0.74 against observed 0.54-0.69). Plot: `results/product_v1/figures/calibration_M1_t90.png`.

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

**Truncation-bias diagnostic.** A separate "Ridge (complete follow-up)" was fit only on train adoptions admitted on or before 2025-10-03 with `time <= 90` (n = 2,856), with the same features, alpha grid, grouped folds and scoring (alpha again 10). On the same 1,001 validation animals its MAE is 16.18 days and its signed error is +1.82 days, against -5.46 days for the main Ridge. This is conservative evidence: restricting to `time <= 90` removes long adoptions and by itself would push predictions shorter, yet predictions became about 7 days longer. Train-label truncation is therefore the main source of the main Ridge model's underprediction, not the log-scale Ridge form. The remaining +1.82 days matches the direction and size of the curve models' errors (drift). Once truncation is removed, Ridge and CS-Cox have nearly the same day-level error (16.18 versus 16.28), so intake-time features carry limited information about adoption timing regardless of model form. This diagnostic is not a selection candidate and is not in the main table; it is the starting point for the conditional-days model planned next.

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

Proportional-hazards check (`results/product_v1/figures/ph_check_*.png`, log(-log S) against log t for adoption):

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

1. **At-intake Brier gains are concentrated in unknown-sex cases**, many of which are not in the promotion ranking population. The operational ranking signal is the landmark any-exit C-index, not the original at-intake adoption BSS.
2. **CS-Cox tiers separate 30-day still rates at d=14 and d=30.** Attention versus soon differs by 8.7 and 14.5 percentage points respectively; confidence intervals overlap, so this is descriptive validation evidence.
3. **Any-exit ranking is moderate.** CS-Cox has C-index 0.527 at d=14 and 0.552 at d=30, with uncertainty intervals that overlap the lookup.
4. **Shelter-occupancy drift is landmark-dependent.** CS-Cox `citl_still` is +0.053 at d=14 and -0.082 at d=30. The intake-level drift conclusion does not transfer unchanged to every stay-duration cohort.
5. **Median remaining stay comes from the conditional survival curve, not adopted-only regression.** Ridge's lower MAE is biased by truncated training labels and predicts days only for animals that were adopted; it cannot answer whether a current resident will leave by adoption, another route, or remain.
6. **Availability and horizon are operational constraints.** The proposed 7-day proxy differs from measured d_min=12, and no model-based 30-day ranking is made beyond day 60.

## 9. Limitations

- **Current data only.** The legacy data was not used; train spans about eight months of intakes, so seasonality cannot be separated from drift and the follow-up horizon is limited to 90 days.
- **Alpha selected on validation.** CS-Cox's validation metrics are slightly optimistic; the final model will be evaluated once on test.
- **IPCW assumption.** It assumes censoring is independent of the outcome. Censoring is set by the cutoff date, so this largely holds, but the drift between early and late admissions may introduce a slight bias.
- **Conditional days.** Predicted days describe time to adoption given adoption within 90 days; adoptions after day 90 are outside the scope.
- **Unresolved records.** The p99 threshold is computed on right-truncated exits, so it is somewhat low and may drop a few animals that were really still in the shelter. For the most recent admissions, "still in the shelter" cannot be told apart from a missing record; this mainly affects the test split.
- **Time floor and ties.** The 0.5-day floor affects 527 train rows (7%) and 629 validation rows.
- **Calibration.** CS-Cox over-predicts adoption in the upper deciles.
- **EDA is descriptive.** Group differences are not causal.
- **No model-based prediction after day 60.** Long-stay animals are flagged by rule until legacy data can support a longer grid.
- **Availability is approximated by days in shelter.** The 7-day business proposal and measured 12-day hazard threshold can both misclassify animals that become available earlier or later.
- **Snapshot range.** Because animals crossing split boundaries were excluded, snapshot evaluation starts in March 2026 and under-represents long stays.

## 10. Next steps

| Decision | Reason |
|---|---|
| Clean and merge the legacy data, then rebuild labels, retrain and re-evaluate with the same pipeline | Short training window; seasonality and drift cannot be separated; small samples for rare categories |
| Hybrid output: CS-Cox (or its successor) for `P_adopt`, plus a conditional quantile model for days trained on fully followed adoptions (starting from the complete-follow-up Ridge) | Curve models barely improve on days; the main Ridge is biased by truncation |
| Try a non-linear or time-varying model (for example a discrete-time LightGBM) | Proportional-hazards violations; moderate C-index; small gain among known-sex animals |
| Handle drift: train the final model on train + validation, consider weighting recent data, monitor predicted versus observed adoption after deployment | About 0.05 of CITL is not explained by features |
| Complete the deferred evaluation items: drift-free skill score (validation's own CIF as null), drift-adjusted calibration, miss rate (adopted animals with `P_adopt < 0.1`), full subgroup report (species, sex, age group, intake condition, intake period) | Deferred to keep this phase in scope |
| Evaluate the final model once on test | Keep the test split independent |
| Replace the day threshold with recorded availability status | Make promotion eligibility operational rather than a duration proxy |
| Merge legacy data and extend the curve grid toward 180 days | Enable model-ranked long stays only when later windows meet support gates |

## 11. Files

| Path | Content |
|---|---|
| `results/austin_current_competing/` | Rebuilt labels, sparse matrices (`X_*.npz`), fitted preprocessor, `audit.json` |
| `baseline_eda.py`, `results/product_v1/eda_*` | EDA script, tables and figures |
| `eval_metrics.py`, `tests/test_eval_metrics.py` | Evaluation metrics and unit tests |
| `src/data_io.py`, `src/models/*.py` | Data loading with leakage guards; lookup (`B0b`), CS-Cox (`M1`) and Ridge |
| `scripts/run_product_v1.sh` | Single shell entry point; resolves the repository root and invokes the configured Python runner |
| `scripts/run_product_v1.py` | Orchestrates EDA, gates, training, baseline/landmark metrics, tier calibration and snapshots; writes per-step metadata |
| `scripts/train_baselines.py`, `scripts/run_eval.py`, `scripts/evaluate_product_outputs.py`, `scripts/run_landmark_eval.py`, `scripts/run_tier_snapshot_eval.py` | Model curves and validation evaluations |
| `results/product_v1/curves/` | Validation curves for population average, lookup and CS-Cox on days 0..90 |
| `results/product_v1/window_support.csv`, `early_exit_hazard.csv`, `decisions.json` | Support gate and measured dashboard boundaries |
| `results/product_v1/validation_landmark_outputs.csv`, `validation_landmark_metrics.csv` | Per-episode conditional outputs, tiers and complete-window validation scores |
| `results/product_v1/landmark_metrics.csv`, `tier_calibration.csv`, `snapshot_tiers.csv` | IPCW landmark metrics, tier calibration CIs and weekly snapshot bootstrap results |
| `results/product_v1/run_log.json` | Config, git commit/dirty state, Python/dependency versions, status and duration for each pipeline step |
| `requirements.txt`, `uv.lock`, `configs/product_v1.yaml`, `src/paths.py` | Pinned environment, deterministic config and `FURCAST_ROOT`-relative paths |
| `tests/test_eval_metrics.py`, `tests/test_models.py`, `tests/test_product_outputs.py`, `tests/test_landmark_eval.py`, `test_guards.py`, `test_pipeline_paths.py` | Baseline, conditional outputs, landmark metrics and normalized path tests |

All data and output roots are resolved by `src/paths.py`: `FURCAST_ROOT` defaults to the repository root and can point to a mounted project root in a container. Fresh-environment reproduction (Python 3.12): `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && bash scripts/run_product_v1.sh && pytest`.
