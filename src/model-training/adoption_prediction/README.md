# PetFinder Adoption Prediction

Predict `P(AdoptionSpeed in {3,4})` from prepared sparse matrices in `results/petfinder_adoption/preprocessing/`. This component does not collect data or fit preprocessing.

Run from the repository root with an unused experiment name:

```bash
# Separate stages, both in Docker.
make adoption-train RUN=baseline_v2
make adoption-evaluate-test RUN=baseline_v2
make adoption-predict RUN=baseline_v2

# Software tests in Docker; not held-out model evaluation.
make adoption-test
```

Alternatively, use `make adoption-workflow RUN=baseline_v3` to orchestrate training and test in Docker. Do not run both alternatives on the same experiment.

| File | Responsibility |
|---|---|
| `train.py` | Fit Dummy + three Logistic candidates, select on validation, save the model and default plot |
| `evaluate_test.py` | Evaluate the frozen model on internal test without fitting or tuning |
| `data.py` | Read prepared inputs and check alignment, labels and group isolation |
| `metrics.py` | Classification, probability and ranking metrics |
| `reporting.py` | Experiment reports and validation diagnostics |
| `files.py` | JSON and checksum helpers |
| `tests/test_training.py` | Software tests using synthetic data |

Training generates 8 core files. Test adds 4. Docker also records its execution metadata. Only the selected model is saved; all four candidates' validation scores are retained.

Local debugging is optional: run `make adoption-sync`, then use commands ending in `-local`. The default model execution environment is Docker.

Runbook: [Docker commands](../../../docs/adoption_prediction_runbook_en.md)

File reference: [Inputs and outputs](../../../docs/adoption_prediction_files_en.md)
