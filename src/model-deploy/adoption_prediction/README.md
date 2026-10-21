# Adoption inference example

`predict.py` loads a saved model and predicts one prepared matrix row. The default command runs inside the training Docker image with matching locked dependencies.

From the repository root:

```bash
make adoption-predict RUN=baseline_v1
```

Inputs come from `results/petfinder_adoption/preprocessing/`; the model comes from `results/petfinder_adoption/experiments/<run>/models/baseline_model.joblib`.

The command predicts validation row 0 and prints `p_slow`, the saved `threshold`, and `predicted_slow`. It does not train or write experiment files. The script also accepts `--split` and `--row` when called directly.

Inputs must match the training feature order and fitted preprocessing. Raw profiles and photos are not accepted. This is a containerized CLI example; HTTP serving and cloud deployment are future work.

Runbook: [Docker commands](../../../docs/adoption_prediction_runbook_en.md)

File reference: [Inputs and outputs](../../../docs/adoption_prediction_files_en.md)
