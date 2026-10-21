# Adoption prediction

Migrated from Ziyu's `adoption_prediction` commit
`b9963610dcb34ed41d45a62e66f0200b2df73233`. Training logic and the nine-file
input SHA-256 contract are preserved. Use these commands from the repository root:

```bash
dvc pull results/adoption_prediction/prepared.dvc
bash src/ml-workflow/adoption_prediction/run.sh test-code
bash src/ml-workflow/adoption_prediction/run.sh train
bash src/ml-workflow/adoption_prediction/run.sh predict \
  --model results/adoption_prediction/experiments/RUN_ID/baseline_model.joblib --row 0
```

The portable predictor reads prepared validation features and never refits them.
It is not an endpoint accepting arbitrary new profiles; that needs a matching raw
profile schema and the training-only preprocessing transform.

The 2026-10-21 reproduction passed 17 code tests and the real input contract.
Train: 6,931 rows; validation: 2,311 rows; 290 features. Logistic regression C=0.1
was selected by validation AP (0.6169); P@20%=0.6847 and R@20%=0.2818.
The F1-selected threshold flags 90.1% of validation profiles, so it is unsuitable
as an unreviewed capacity-limited operational alert threshold. Ranking metrics
provide a more useful starting point for limited staff capacity.

This run did not score the held-out test set. Older teammate reports under
`docs/reports/adoption_prediction/` are historical, separate experiments.
The target is `AdoptionSpeed in {3,4}`, not LOS days. No Austin labels are merged.
The TA's requested rescuer sensitivity and group-bootstrap analysis remain
follow-up work. See the reproduction report under `docs/reports/adoption_prediction/2026-10-21/`.
