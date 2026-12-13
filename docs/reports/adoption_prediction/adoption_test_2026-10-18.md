# Frozen Baseline: Internal Test Evaluation

Training run: `20261018T192203259776Z`. Model: **logistic_C0.1**.
Model SHA-256: `64d111c7c4afc485b7595924bf5787a07b6570deb5bdb71e303e1c07b4197d70`.
Input snapshot: `318c68365c25ef7d6000e4f0ae2d9fe0f3ce387688b71d72dc7a4232ed19fdfd`.

Evaluate 2,311 held-out profiles with 290 prepared features; 1,125 are slow-adoption cases.
Use the saved validation-selected threshold **0.323809254042** and ranking tie-break seed 215.
No model fitting, model selection, preprocessing fitting, or threshold tuning occurs in this evaluation.

| Metric | Validation (used for selection) | Internal test |
|---|---:|---:|
| AP | 0.6169 | 0.6000 |
| Precision@20% | 0.6847 | 0.6631 |
| Recall@20% | 0.2818 | 0.2729 |
| ROC-AUC | 0.6312 | 0.6142 |
| Brier | 0.2363 | 0.2404 |
| F1 at saved threshold | 0.6608 | 0.6506 |

## Operational interpretation
Reviewing the highest-scoring 20% means 463 profiles; 307 of them are actually slow, out of 1125 total slow cases.
The saved classification threshold flags 2115 profiles (91.5%). This is a separate rule from top-20% review.

## Interpretation and next steps
These are the held-out results for this frozen baseline, not a new model-selection sweep.
The validation/test difference reflects different held-out groups as well as selection on validation; it does not identify the cause of errors by itself.
The largest test split group contains 976 profiles (42.2%); rows are not independent, so future uncertainty estimates should account for groups.
This internal split comes from the labeled PetFinder cohort, not the official unlabeled Kaggle test. It is not temporal or prospective shelter validation.
Retain these results as the frozen baseline reference. Make subsequent tuning decisions on training/validation, and disclose test reuse in later comparisons.

## Reproduction and verification

Executed locally with the locked uv environment on 2026-10-18:

```bash
make adoption-evaluate-test ADOPTION_RUN_DIR=outputs/adoption_training/petfinder_20261018T192203259776Z
```

The command exited successfully. All 17 component tests passed, including checks
that evaluation cannot fit or retune, preserves original inputs/artifacts, rejects
a modified model or different snapshot, and refuses to overwrite evaluation results.
The nine input file hashes, saved model hash, and original training manifest hash
were verified unchanged after the real evaluation.

The training model was originally produced in Docker; this held-out evaluation
ran locally with the same pinned model-library versions. Original training records
remain historical; the separate evaluation manifest records the completed test.

Complete local artifacts are under
`outputs/adoption_training/petfinder_20261018T192203259776Z/test_evaluation/`.
Individual predictions remain ignored by Git. This report contains aggregate results.
