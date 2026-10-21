# Adoption Prediction: Docker Runbook

This component reads prepared PetFinder data, trains a slow-adoption baseline, saves validation/test results, and loads the saved model for prediction. Data collection and preprocessing are outside its scope.

## 1. Data and task

The prepared input package is located inside the repository:

```text
results/petfinder_adoption/preprocessing/
```

This package contains preprocessed data, not the original Kaggle CSVs. Default commands read it directly; no import from an external package directory is required.

| Input | Current contents | Purpose |
|---|---|---|
| `X_train.npz`, `labels_train.csv` | 6,931 rows, 290 features | Learn model parameters |
| `X_validation.npz`, `labels_validation.csv` | 2,311 rows, 290 features | Select the model and classification threshold |
| `X_test.npz`, `labels_test.csv` | 2,311 rows, 290 features | Evaluate the frozen model |
| `feature_names.json` | Ordered feature names | Check column order |
| `feature_policy.json` | Allowed fields and policy | Record the feature definition |
| `audit.json` | Split method and expected shapes | Check the data structure |

Current features come from `Type`, `Breed1/2`, `Gender`, `Color1/2/3`, `MaturitySize`, `FurLength`, `State`, and `Age`. Both cats and dogs are included. Text and image features are not currently used.

The package's `train_fitted_preprocessor.joblib` can transform new raw profiles into the same feature representation. Current training and prediction examples read prepared matrices and do not refit preprocessing. Other audit tables and the image manifest are not model inputs.

Target definition:

```python
y = labels["AdoptionSpeed"].isin([3, 4]).astype(int)
```

Original categories are 0–4. Categories 3 and 4 map to slow adoption (`1`); categories 0, 1, and 2 map to `0`. The model outputs `p_slow`, an estimated probability of the slow-adoption category, not an exact number of days.

## 2. Environment and responsibilities

Run commands from the repository root, which contains `Makefile`. The host requires Docker with Compose, Make, and Python 3. Host Python only launches containers; model dependencies are installed inside Docker. Start Docker and check the environment:

```bash
python3 --version
make --version
docker version
docker compose version
```

The prepared data directory must already exist. Explicitly use a new `RUN` for training or a full workflow, and the matching existing `RUN` for test evaluation and prediction. Omitting `RUN` selects `baseline_v1`, which is not an appropriate default for creating a new experiment.

The Dockerfile installs locked dependencies from the component's `pyproject.toml` and `uv.lock`. The default launcher uses `docker cp` to transfer repository data and experiment files, avoiding host directory-sharing requirements. Container paths are `/data` and `/outputs/run`.

| Command | Environment | Responsibility |
|---|---|---|
| `make adoption-train-local RUN=<new_name>` | Docker | Train, select on validation, and generate diagnostics |
| `make adoption-evaluate-test-local RUN=<existing_name>` | Docker | Load the frozen model and evaluate test |
| `make adoption-workflow-local RUN=<new_name>` | Docker | Orchestrate training followed by test |
| `make adoption-predict-local RUN=<existing_name>` | Docker | Predict one prepared profile |
| `make adoption-test-local` | Docker | Run software tests on synthetic data |

`train.py` does not call test evaluation. `evaluate_test.py` does not fit models. `ml-workflow/run.py` orchestrates the two stages. If training fails, the workflow stops before test evaluation.

## 3. Run training, validation, and test in one command

```bash
make adoption-workflow-local RUN=baseline_v2
```

Choose an experiment name that does not already exist. The command builds the image, creates a temporary container, and then:

1. Copies the repository's prepared data to `/data`.
2. Fits Dummy prior and three Logistic Regression candidates on training data.
3. Selects the model by validation AP and the classification threshold by validation F1.
4. Saves the model, validation metrics, predictions, report, and diagnostic figure.
5. Loads the saved model and evaluates test without refitting or retuning.
6. Exports artifacts, records container metadata, and removes the temporary container.

Outputs are saved under:

```text
results/petfinder_adoption/experiments/baseline_v2/
```

The default Docker workflow produces 12 core artifacts plus `container_execution.json`: 13 files in total. Existing experiments are not overwritten.

The workflow already includes test evaluation; do not run `adoption-evaluate-test` again for this experiment. Further tuning should use training/validation data. A test set whose results have already been inspected is not a fresh unseen evaluation set.

## 4. Run the stages separately

To inspect validation results before test evaluation:

```bash
make adoption-train-local RUN=baseline_v3
```

This produces 8 core training/validation files and a container execution record. It does not evaluate test.

When ready to evaluate the frozen model:

```bash
make adoption-evaluate-test-local RUN=baseline_v3
```

This adds 4 test files and `container_evaluation.json`. The model and training record remain unchanged. Existing test evaluation records prevent another evaluation from overwriting the results.

Choose either the one-command workflow or the separate stages. Do not run both approaches on the same experiment directory.

## 5. How training works

The core operations are in [train.py](../src/model-training/adoption_prediction/train.py):

```python
model.fit(data.x_train, data.y_train)
probability = model.predict_proba(data.x_validation)[:, positive_column]
```

For example, a profile with `AdoptionSpeed=3` has training label `1`. Its input row contains 290 numbers. The model learns feature weights from training data and might output a probability such as `0.68` for another validation profile.

| Candidate | Purpose |
|---|---|
| Dummy prior | Predict the training positive rate for every profile as a no-feature reference |
| Logistic C=0.1 | Stronger regularization |
| Logistic C=1 | Intermediate regularization |
| Logistic C=10 | Weaker regularization |

Settings are `solver=lbfgs`, `max_iter=2000`, `tol=1e-6`, and seed 215. No class weighting or resampling is applied. Non-convergence causes the run to fail.

Validation AP selects the model. Only the selected candidate is saved as `baseline_model.joblib`; scores for all four candidates are retained. Validation F1 selects a separate classification threshold. This threshold is independent of reviewing only the highest-risk 20%.

## 6. Read results and plots

| File | What to inspect |
|---|---|
| `metrics/validation_experiments.csv` | Validation performance of all four candidates |
| `metrics/validation_selected.json` | Selected model's validation metrics at the saved threshold |
| `metrics/test_metrics.json` | Frozen model's test metrics |
| `predictions/*_predictions.csv` | Per-profile labels, probabilities, and predictions |
| `reports/experiment_report.md` | Experiment rationale and validation results |
| `reports/test_report.md` | Test results and limitations |
| `reports/validation_diagnostics.png` | Default validation diagnostic figure |

The figure contains precision-recall curves, a calibration plot, and recall versus review capacity. No separate test figure is currently generated.

Higher AP and ROC-AUC are better; lower Brier is better. Precision@20% measures the slow-adoption share of the review list. Recall@20% measures the share of all slow-adoption cases found by that list.

For example, the frozen baseline's highest-risk 20% contains 463 test profiles, including 307 slow cases, out of 1,125 slow cases in the entire test set:

```text
Precision@20% = 307 / 463 = 66.31%
Recall@20%    = 307 / 1125 = 27.29%
```

The baseline's F1-selected threshold flags approximately 91.5% of test profiles. Classification labels and limited review capacity therefore implement different rules. Probabilities have not undergone a separate calibration experiment.

## 7. Load the saved model

```bash
make adoption-predict-local RUN=baseline_v2
```

The container loads the selected experiment's model and validation row 0 without training. Example output:

```json
{
  "split": "validation",
  "matrix_row": 0,
  "p_slow": 0.402,
  "threshold": 0.323809,
  "predicted_slow": 1
}
```

Because `0.402 >= 0.323809`, the predicted class is 1. These example values come from the current baseline; different models or data may produce different values. The interface accepts prepared matrices, not raw profiles or photos, and is not an HTTP service.

## 8. Software tests, debugging, and DVC

Software testing is separate from held-out model evaluation:

```bash
make adoption-test-local
```

Synthetic fixtures check target consistency, group isolation, model persistence, and test evaluation without fitting.

For optional host debugging, install the locked environment with `make adoption-sync`, then use commands ending in `-local`: `adoption-train-local`, `adoption-evaluate-test-local`, `adoption-workflow-local`, `adoption-predict-local`, and `adoption-test-local`. The default model execution environment is Docker.

DVC manages prepared data and experiment directories on the host. DVC commands require host uv; run `make adoption-sync` before first use.

```bash
# Track the prepared data and this experiment.
make adoption-track RUN=baseline_v2

# Check tracked local files.
make adoption-status

# Upload all tracked Adoption artifacts when publishing this version.
make adoption-push

# Restore an already-uploaded version on another checkout.
make adoption-pull
```

The Adoption remote is `adoption`, at `gs://ac215-furcast/petfinder-adoption`. Both Adoption pointers explicitly select `remote: adoption`, so the team-wide default remains unchanged. Push and pull require Google Cloud credentials and bucket permissions. A configured remote does not establish that uploads have succeeded. Training does not automatically upload data.

Git tracks `.dvc` pointers; DVC tracks the actual matrices, models, and experiment artifacts. Prepared data and each experiment have separate pointers but share one remote. Do not independently track both the entire experiments parent directory and its children.

## 9. Team integration

The shared `compose.yaml` keeps the other team services and uses the `adoption-train` service for this component. CI builds Adoption with its component directory as the Docker context and runs its tests with the locked Python environment.

The Make workflow uses Docker copy transport. Its containers disable networking and drop Linux capabilities. The optional Compose bind-mount service also uses the team's read-only root filesystem and `/tmp` temporary filesystem. Copy-mode containers use a writable container layer for exported outputs.

When the team launcher `scripts/run_ms2.sh --profile adoption` is used, Adoption training outputs default to the fresh demonstration directory under `FURCAST_RUN_DIR/adoption`. The standalone Make commands continue to use `results/petfinder_adoption/experiments/`. The full team launcher also runs the photo pipeline and requires its inputs.

The compatibility entry point accepts Make assignments:

```bash
bash src/ml-workflow/adoption_prediction/run.sh workflow RUN=baseline_v4
```

Legacy `--output-dir` and `--snapshot-manifest` flags are not accepted by the current scripts. Use the documented Make commands and prepared data path.

## 10. Current scope

Implemented: a tabular baseline, internal validation/test, artifact version records, and container execution. Text/image fusion, temporal validation, probability calibration, HTTP serving, Vertex AI Pipelines, and production monitoring are not implemented.

See the [file reference](adoption_prediction_files_en.md) for inputs, outputs, and code examples. Earlier layouts and format changes are recorded in [integration history](adoption_prediction_history_en.md).
