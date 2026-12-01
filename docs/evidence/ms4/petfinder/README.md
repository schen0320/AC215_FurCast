# MS4 follow-up: does the largest rescuer drive PetFinder's MS2 test scores?

**On this split, the largest rescuer did not inflate the model's ranking scores.** Removing that rescuer's 441 profiles raised average precision from 0.6000 to 0.6198 and ROC-AUC from 0.6142 to 0.6462. The model ranked this rescuer's profiles less well than the rest. These results describe one already-inspected cohort, not a causal effect or a reason to remove that rescuer from the evaluation.

We directly scored the archived October 21 MS2 PetFinder LogisticRegression C=0.1 checkpoint on its original fixed internal test. We did not train, select a new model, tune the threshold, or touch Austin. This is a diagnostic of slow adoption (AdoptionSpeed 3/4), not prospective shelter evaluation.

| Evaluation slice | Profiles | Slow share | AP | ROC-AUC | Brier ↓ | Precision@20% | Recall@20% | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full internal test | 2,311 | 48.68% | 0.6000 | 0.6142 | 0.2404 | 0.6631 | 0.2729 | 0.6506 |
| Largest RescuerID only | 441 | 50.79% | 0.4840 | 0.4438 | 0.2653 | 0.4382 | 0.1741 | 0.6583 |
| Excluding that RescuerID | 1,870 | 48.18% | 0.6198 | 0.6462 | 0.2345 | 0.6684 | 0.2775 | 0.6487 |
| Excluding largest split group (secondary) | 1,335 | 50.71% | 0.6605 | 0.6738 | 0.2299 | 0.7303 | 0.2880 | 0.6741 |

The 976-profile figure in the [MS2 historical report](../../../reports/adoption_prediction/adoption_test_2026-10-18.md) describes a **split group of 13 rescuers**, including all 441 profiles of the single largest rescuer. They are different exclusions. We identified the largest rescuer by frequency, before calculating its metrics. The threshold remained fixed at 0.3238092638630866 for F1; the top 20% review list was ranked separately within each slice using the historical seed 215. Removing the largest rescuer raises precision@20% by only 0.54 percentage points; F1 declines slightly. We report **all** profiles as the primary reference. We do not claim statistical significance or that this score generalizes to new rescuers.

## Evidence and reproduction

- Model: archived run `20261021T035907023998Z`, SHA-256 `8055d503334ed31415b813038364f2d52a4cec2779a3eb23cc087bace7acf20d`. The [committed training manifest](../../../reports/adoption_prediction/2026-10-21/run_manifest.json) exactly matches the archive. All nine prepared input hashes and the model's ordered features, threshold, and snapshot were checked before scoring.
- The validation prediction CSV reproduced the original archived CSV byte for byte. The new test prediction CSV was hashed in memory, not published. A separate replay of the preselected October 21 fit reproduced the same model bytes and test-score CSV hash. The table above comes from the **archived model**, not the replay.
- The historical October 18 checkpoint has a different model hash. All six full-test metrics for October 21 agree with the October 18 published report to its displayed four decimals, including 307 slow cases among 463 high-ranked profiles. This is concordance, not evidence the two checkpoint files are identical.
- [Full scores, counts, versions and checksums](frozen_scores.json) · [Verified cohort composition](cohort_notes.md). Only aggregates and checksums are published.

With the team's archived `FurCast_Adoption_Delivery_2026-10-21.zip` and the locked MS2 Python environment (or the exact packages recorded in `frozen_scores.json`), run from the repository root:

```bash
python docs/evidence/ms4/petfinder/score_frozen_delivery.py /path/to/FurCast_Adoption_Delivery_2026-10-21.zip
```

The script verifies the archive, run manifest and model hashes before loading the saved model, refuses mismatched scoring-library versions, and writes aggregate JSON to standard output. It does not save per-pet data or publish the model.
