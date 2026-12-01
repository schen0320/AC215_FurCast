# Austin MS4: selection and final held-out results

**Final offline selection: retain the original Cox reference and the unweighted LightGBM
baseline. Both selected versions completed their held-out test once. No deployment or
production pointer changed.** The recent Cox full refit was completed and rejected by the
predeclared validation rule; its test was not scored.

Branch: `codex/ms3-austin-merged-competing-v1`. Training, validation selection, freeze and
test evaluation used code `f0a18b0f7c665f5eb536bf11305e93a2456882cf` on 2026-11-29.
[TA follow-up: service alerts and the separate MS2 PetFinder check](ms4_ta_followup.md) ·
[Final evidence](evidence/ms4/austin_final/README.md) ·
[Commands and once-only protocol](evidence/ms4/austin_final/reproduce.md).

## Recent Cox full retraining and validation

The window was fixed **before new validation predictions**, using only frozen train
dates, event counts and follow-up: **2025-07-01 through 2026-01-01**, America/Chicago,
the latest six calendar months within `current_competing/v1`. This retains more mature
follow-up than October–December alone. It contains **5,014 episodes / 4,874 animals**:
2,499 adoption, 1,987 other exit and 528 censored. At-risk counts at days 30/60/90 are
**1,373 / 584 / 231**.

Internal tuning fits July–September admissions as of October 1 (2,841 rows), then uses
October–December train admissions as of January 1 (2,116 rows after excluding 57 episodes
of 52 animals seen in the earlier fold). The early fold recensored 656 later events.
Original event=0 was never unblinded with snapshot outcomes. Each final cause-specific
coefficient vector **and baseline** was then refitted on all 5,014 recent rows at its selected
alpha. The original 86-column preprocessor/order was retained, without refitting it.

Internal Uno C-index tuning used a predeclared 60-day horizon: the internal folds had
only 8 / 3 at risk at day 90. The strongest alpha within 0.002 of the best was selected:
adoption 0.17953165486039918; other exit 0.14025890259602738. Final prediction still uses
the unchanged API 0–90-day remaining-any-exit median, at landmarks d0/d30.

Both checkpoints were scored on the same frozen validation, API conversion and original
7,398-row train censoring reference. The original reference again matched the previously
verified values; the earlier M1/version audit and LightGBM comparison were reused.

| Validation | Median exceed, original → full refit (target 50%) | C-index, original → full refit | Finite medians, original → full refit | Lower bounds, original → full refit |
|---|---:|---:|---:|---:|
| d0, n=5,755 | 36.36% → 38.61% | 0.5851 → 0.5412 | 5,755 → 5,755 | 0 → 0 |
| d30, n=881 | 56.89% → 54.15% | 0.5576 → 0.5639 | 863 → 881 | 18 → 0 |

Median calibration improved at both landmarks, including the common finite-median subset.
However, intake ranking declined by 0.043877; day30 ranking improved by 0.006312.
The predeclared practical gate required improvement at both calibration points, at least
one improvement of 2 percentage points, no C-index/coverage deterioration, valid outputs
and at least 30 recent-train rows at risk at day90. **Keep original Cox.** This is a
conservative decision rule, not a significance or statistical noninferiority claim.
[Full results and cohort audit](evidence/ms4/austin_final/recent_full_refit.json) ·
[Full-precision validation table](evidence/ms4/austin_final/cox_validation.csv).

The earlier **baseline-only** experiment remains separate: with its own shared earlier-period
coefficients, exceedance moved 34.90%→38.20% and 58.45%→52.31%. Its control was not the
served reference. It was not repeated or tested here.
[Historical baseline-only evidence](evidence/ms4/austin_training/cox_recalibration/README.md).

## Freeze before final test

A prior-results audit found no formal final-test evidence in the inspected local records,
remote trees or 17 extant Austin GCS model runs. This does not cover unpublished/deleted
runs or missing historical Git objects.
[Timestamped scope and limitations](evidence/ms4/austin_final/status_audit.json).

Selection froze at **2026-11-29 15:00:23 UTC**, before either test target was opened.
Its private manifest SHA256 is
`f7b0317fc2222410f8bfc518bc90ffe5c00197e7b571e207c2a5c3dce8d9bde1`.
The [public selection record](evidence/ms4/austin_final/selection.json) pins code,
data, complete feature order, checkpoint/preprocessor/schema hashes and scoring definitions.

- **Cox:** `jdimt3hz` reference, current-only v1, 86 columns; training code `b75cb474`,
  checkpoint SHA256 beginning `05b7c724`, preprocessor `fd81ad48`.
- **LightGBM:** existing seed-42 run02 unweighted baseline, combined v1, legacy >=2020,
  63,065-row training reference; 90 encoded + 2 landmark inputs. Training code `ed9264b`,
  checkpoint `1f5bf035`, preprocessor `f8e47126`, 118 trees. It was not retrained.
  The earlier baseline/IPCW validation mean Brier was 0.184030 / 0.184367; retain baseline.
  [Historical comparison](evidence/ms4/austin_training/lightgbm_ipcw/README.md).

The exclusive test ledger is keyed by frozen test-label MD5 and model family in the
repository's shared Git directory, independent of output/selection location. Each selected
family has one intent and one completed result. Test hashes were checked only after the
freeze and intent; the mixed master-label table was never opened. No rejected Cox or IPCW
candidate was test-scored, and no selection changed after test.

## Final held-out test: selected Cox only

Current-only v1; original full train supplies the C-index censoring reference.
IPCW exceedance/Brier use the scored landmark's censoring KM, matching validation.

| Landmark | At risk / finite median | Median exceed (target 50%) | C-index | Lower-bound only | IPCW effective rows |
|---|---:|---:|---:|---:|---:|
| d0 | 3,440 / 3,440 | 0.335863 | 0.588439 | 0 | 1,923.09 |
| d30 | 483 / 477 | 0.536359 | 0.535177 | 6 | 147.87 |

Intake medians remain too long; day30 exceedance is closer to 50%. At day30, the six
lower bounds mean at least 60 remaining days, not exact medians. Kish effective rows
are weight diagnostics, not independent animals. Tail evidence is limited: only 20 test
episodes were observed beyond day90. The tiny lower-bound subgroup's unnormalized IPCW
estimate exceeds 1; it is retained as an instability diagnostic, not interpreted as a probability.
[Exact Cox test table](evidence/ms4/austin_final/cox_test.csv).

## Final held-out test: selected LightGBM only

Combined v1; same frozen test labels/membership, 90+2 inputs. Horizon=30; BSS null and
C-index references use the original legacy>=2020 filtered train. G is estimated on each
scored test landmark, as in validation; this is evaluation nuisance estimation, not model fitting.

| Landmark | At risk | IPCW Brier ↓ | AUC ↑ | BSS ↑ | CITL (target 0) |
|---|---:|---:|---:|---:|---:|
| d0 | 3,440 | 0.171581 | 0.798811 | 0.237428 | -0.043118 |
| d30 | 483 | 0.229705 | 0.656294 | 0.076675 | -0.011221 |

**Equal-weight mean IPCW Brier: 0.200643.** This is not weighted by landmark sample size.
The test is now consumed; these numbers must not be used to change parameters, windows
or selected checkpoints. [Exact LightGBM table](evidence/ms4/austin_final/lgbm_test.csv) ·
[Both complete aggregate results](evidence/ms4/austin_final/test_results.json).

## Production is a separate version

Read-only Cloud Run inspection found `furcast-austin-los-00004-qeg` serving 100% of traffic.
Its adoption-model configuration still points to **LightGBM `dgc7360k`**, not the tested
run02 baseline. Cox is configured through DVC `product_v1/M1`, not a direct `jdimt3hz`
binding; historical validation median/bound equality does not establish identical runtime
artifact bytes. Runtime model hashes were not obtained.
[Production configuration evidence](evidence/ms4/austin_final/production.json).
No deployment, service configuration or production pointer changed.

## Verification and limits

Both formal test runs exited 0; saved artifact hashes, paired transformations, feature
order and frozen test bytes passed. All test opens followed the matching selection and
canonical intent. The full refit and once-only gates added 25 passing fixture tests;
fixtures are not model-effect evidence. [Run records](evidence/ms4/austin_final/executions.json).

The fixed preprocessor saw all original train covariates, cohort eligibility is retrospective,
and event dates do not prove historical ingestion availability. Legacy identity uncertainty
and administrative-censoring assumptions remain for LightGBM. Results are point estimates,
without significance or generalization-gain claims. Models, raw records, individual predictions,
credentials and complete local logs are not committed. Any later improvement needs a new,
independent evaluation plan; this held-out test must not become another tuning split.
