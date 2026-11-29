# Which rescuer was largest in the MS2 internal test?

The actual largest **RescuerID** accounts for **441/2,311 profiles (19.08%)**. All 441 fall inside the previously reported **976-profile split group**, which spans **13 rescuers**. Removing that whole split group would discard another 535 profiles and answer a different question.

| Internal-test slice | Profiles | Slow listings (AdoptionSpeed 3 or 4) | Slow share |
| --- | ---: | ---: | ---: |
| All profiles | 2,311 | 1,125 | 48.68% |
| Largest rescuer only | 441 | 224 | 50.79% |
| Excluding largest rescuer | 1,870 | 901 | 48.18% |
| Largest split group only | 976 | 448 | 45.90% |
| Excluding largest split group | 1,335 | 677 | 50.71% |

This rescuer is also the unique largest across all three fixed splits. No rescuer ID appears in more than one split. Removing the largest rescuer lowers the observed slow-listing share by 0.50 percentage points relative to the full test. That change is in the **labels**, not model performance. The [completed model sensitivity report](README.md) scores the archived model and compares AP, ranking precision, and Brier with and without the largest rescuer. This is a sensitivity analysis of an already inspected test, not another independent test.

## Provenance and reproduction

The team’s archived data starter ZIP (`FurCast_Data_Starter_2026-10-12.zip`, SHA-256 `985f96f4fc23931b31f3dda96e74f1710f4c3216684f10b7268546a25cebe705`) contains byte-identical MS2 train, validation and test labels. Each file was checked against the committed [MS2 DVC recovery evidence](../../ms2/local-mac-20261021/adoption-prepared-recovery.json) before aggregation. No model training, prediction, or threshold tuning took place. The results do not expose rescuer or pet identifiers.

From the repository root, compare the output to [cohort_counts.json](cohort_counts.json):

```bash
python docs/evidence/ms4/petfinder/cohort_counts.py results/petfinder_adoption/preprocessing
# Alternatively, pass the team starter ZIP path instead of the directory.
```
