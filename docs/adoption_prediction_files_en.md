# Adoption Prediction: Files, Inputs, and Outputs

This component reads prepared data from `results/petfinder_adoption/preprocessing/`. Training, test evaluation, and prediction run in Docker by default. The workflow orchestrates separate training and evaluation scripts. See the [runbook](adoption_prediction_runbook_en.md) for operating instructions.

## 1. Current layout

```text
results/petfinder_adoption/
├── preprocessing/                 # Prepared matrices, labels and metadata
├── preprocessing.dvc
└── experiments/
    ├── <run>/                     # One experiment's artifacts
    └── <run>.dvc
src/
├── model-training/adoption_prediction/
│   ├── train.py
│   ├── evaluate_test.py
│   ├── data.py
│   ├── metrics.py
│   ├── reporting.py
│   ├── files.py
│   ├── tests/test_training.py
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── pyproject.toml
│   ├── uv.lock
│   └── README.md
├── ml-workflow/adoption_prediction/
│   ├── run.py
│   ├── run.sh
│   ├── run_container.py
│   └── README.md
└── model-deploy/adoption_prediction/
    ├── predict.py
    └── README.md
```

## 2. Prepared data package

Encoding and splitting are already complete. This component neither generates these inputs nor refits preprocessing.

| File | Contents and usage |
|---|---|
| `X_train.npz`, `X_validation.npz`, `X_test.npz` | Sparse feature matrices; read by `data.load_split()` using `load_npz()` |
| `labels_train.csv`, `labels_validation.csv`, `labels_test.csv` | `PetID`, row index, groups, original category, and binary label; aligned with the corresponding matrix |
| `feature_names.json` | 290 ordered feature names; saved in the model bundle and checked at inference |
| `feature_policy.json` | Original-field policy; recorded and checked for prohibited fields during training |
| `audit.json` | Upstream audit, split method, and expected matrix shapes |
| `train_fitted_preprocessor.joblib` | Fitted encoder/scaler for future raw-profile transformation; not called by current matrix inference |
| `features.csv` | Feature table retained by preprocessing; not the matrix directly loaded by training |
| `labels_and_splits.csv` | Combined labels and split assignments; training uses the separate split label files |
| `breed_coverage.csv` | Breed coverage audit |
| `listing_duplicate_links.csv` | Duplicate-profile relationships for auditing |
| `listing_review.csv` | Profile review records |
| `optional_json_audit.json` | Audit of optional JSON data |
| `prepared_image_manifest.csv` | Image inventory; does not mean the current model uses image features |

`REQUIRED_FILES` in `data.py` defines the nine-file training contract: three matrices, three label files, and three JSON metadata files. Runtime SHA-256 hashes connect the model to its exact inputs. DVC tracks the entire prepared package directory.

Example read operations:

```python
x = load_npz(data_dir / "X_train.npz").tocsr()
labels = pd.read_csv(data_dir / "labels_train.csv")
y = labels["AdoptionSpeed"].isin([3, 4]).astype(int).to_numpy()
```

One row of `x` represents one profile; columns are encoded features. The corresponding row of `y` is its target. The current training matrix has shape `(6931, 290)`. `matrix_row` checks that labels follow matrix row order.

## 3. Source responsibilities

| File | Input | Output or responsibility |
|---|---|---|
| [train.py](../src/model-training/adoption_prediction/train.py) | Prepared data, new run directory, C candidates, seed | Training and validation selection; saves model/validation artifacts; does not evaluate test |
| [evaluate_test.py](../src/model-training/adoption_prediction/evaluate_test.py) | Successful training run and the same data package | Frozen-model test artifacts; no fitting or threshold tuning |
| [data.py](../src/model-training/adoption_prediction/data.py) | Matrices, labels, metadata | Validate shapes, row order, labels, and group separation; return data |
| [metrics.py](../src/model-training/adoption_prediction/metrics.py) | True labels, probabilities, threshold | AP, ROC-AUC, Brier, F1, ranking metrics, and threshold selection |
| [reporting.py](../src/model-training/adoption_prediction/reporting.py) | Metrics, predictions, run information | Markdown reports and validation PNG |
| [files.py](../src/model-training/adoption_prediction/files.py) | Paths or dictionaries | JSON I/O and SHA-256 |
| [tests/test_training.py](../src/model-training/adoption_prediction/tests/test_training.py) | Synthetic data | Test data boundaries, metrics, and frozen-model evaluation; not real test-set scoring |
| `Dockerfile` | Locked dependencies, training source, software tests | Reproducible model runtime image |
| `.dockerignore` | Build directory | Include only required source, dependencies, and tests |
| `pyproject.toml`, `uv.lock` | Dependency definitions and pinned versions | Create the Python environment inside Docker |
| Component `README.md` files | No runtime inputs | Explain component purpose and entry points |

Training loads train/validation data and checks test identity metadata for overlap. Hashing test files does not use test targets for tuning.

## 4. Experiment artifacts

Here, `R` means `results/petfinder_adoption/experiments/<run>/`. A complete train/test run produces 12 core files by default:

```text
R/
├── models/baseline_model.joblib
├── metrics/
│   ├── validation_experiments.csv
│   ├── validation_selected.json
│   ├── test_metrics.json
│   └── evaluation_manifest.json
├── predictions/
│   ├── validation_predictions.csv
│   └── test_predictions.csv
├── reports/
│   ├── experiment_report.md
│   ├── test_report.md
│   └── validation_diagnostics.png
├── logs/training.log
└── run_manifest.json
```

| File | Writer | Inputs, contents, and purpose |
|---|---|---|
| `models/baseline_model.joblib` | `train.execute()` → `joblib.dump()` | Selected model, threshold, feature names, target, and input fingerprint; used for inference |
| `metrics/validation_experiments.csv` | `train.execute()` → `experiments.to_csv()` | Four candidates' validation metrics and fitting times; supports model selection |
| `metrics/validation_selected.json` | `train.execute()` → `write_json()` | Selected model's metrics at the saved threshold, ranking counts, and confusion matrix |
| `predictions/validation_predictions.csv` | `train.execute()` → `DataFrame.to_csv()` | Validation `PetID`, `matrix_row`, `y_true`, `p_slow`, `predicted_slow`; supports error analysis |
| `reports/experiment_report.md` | `reporting.save_report()` | Task, settings, validation results, rationale, and limits; covers training/validation only |
| `reports/validation_diagnostics.png` | `reporting.save_plots()` → `fig.savefig()` | Validation PR curves, calibration plot, and recall versus review capacity; generated by default |
| `logs/training.log` | `train.main()` → `logging.FileHandler()` | Training progress, candidate scores, and error traces |
| `run_manifest.json` | `train.main()`, `train.execute()` | Status, parameters, dependencies, source/input/artifact hashes; supports reproducibility |
| `metrics/test_metrics.json` | `evaluate_test.evaluate_run()` → `write_json()` | Frozen-model test metrics and confusion matrix |
| `predictions/test_predictions.csv` | `evaluate_test.evaluate_run()` → `DataFrame.to_csv()` | Per-profile test labels, probabilities, and classifications |
| `reports/test_report.md` | `reporting.save_test_report()` | Validation/test comparison, operational interpretation, and limitations |
| `metrics/evaluation_manifest.json` | `evaluate_test.evaluate_run()` → `write_json()` | Model/input fingerprints, threshold, environment, and status; records no refitting or retuning |

### Model bundle

Excerpt from the save operation:

```python
joblib.dump({
    "model": best_model,
    "threshold": threshold,
    "target": manifest["target"],
    "feature_names": data.feature_names,
    "snapshot_sha256": data.snapshot_sha256,
}, models_dir / "baseline_model.joblib")
```

This contains one selected model, not all four candidates. The comparison table retains the other candidates' metrics for the baseline experiment record.

### Metrics and per-profile predictions

```python
probability = model.predict_proba(x_test)[:, positive_column]
predicted = (probability >= threshold).astype(int)
```

If a profile has `p_slow=0.68` and the saved threshold is `0.3238`, its `predicted_slow` is `1`. Comparing it with `y_true` determines whether the classification is correct.

The confusion matrix is embedded in the metrics JSON:

```python
metrics["confusion_matrix"] = confusion_matrix(
    y_test, probability >= threshold, labels=[0, 1]
).tolist()
```

Rows are actual classes 0/1; columns are predicted classes 0/1. For example, `[[125, 1061], [71, 1054]]` means 125 true negatives, 1,061 false positives, 71 missed slow cases, and 1,054 correctly identified slow cases.

### Two execution records

`run_manifest.json` records training. Its `test_evaluated=false` means training does not evaluate test. After test evaluation, `metrics/evaluation_manifest.json` records `test_evaluated=true`. Each stage records its own status without rewriting earlier evidence.

Evaluation stops if the model, input version, feature order, or saved threshold does not match. The training report does not replace the test report; read `test_report.md` for test conclusions.

## 5. Workflow and Docker

[run.py](../src/ml-workflow/adoption_prediction/run.py) orchestrates existing scripts without implementing the training algorithm:

```python
subprocess.run([sys.executable, "train.py", *paths, plot_option],
               cwd=args.training_dir, check=True)
if args.evaluate_test:
    subprocess.run([sys.executable, "evaluate_test.py", *paths],
                   cwd=args.training_dir, check=True)
```

`run.py` enables test and plots by default. Its `--no-evaluate-test` option skips test; `--no-plots` skips plots. These are not options of the Docker launcher `run_container.py`, and current Make targets do not forward them. `--training-dir` locates the training scripts; it is `/app` inside Docker.

[run_container.py](../src/ml-workflow/adoption_prediction/run_container.py) is a host-side launcher using Python's standard library to manage Docker. It does not fit models on the host.

| `--stage` | Container execution | Command |
|---|---|---|
| `train` | `/app/train.py` | `make adoption-train` |
| `evaluate-test` | `/app/evaluate_test.py` | `make adoption-evaluate-test` |
| `workflow` | Copied `run.py` calls both scripts | `make adoption-workflow` |
| `predict` | Copied `predict.py` | `make adoption-predict` |

`run.sh` preserves a shell entry point and dispatches modes to Make targets; arguments use `RUN=name` assignments. The launcher builds the model image, creates a container without network access, and copies prepared data to `/data`. Test and prediction also copy an existing experiment to `/outputs/run`. Workflow and inference entry points are copied from their respective source components.

After training or a workflow, artifacts are exported and `container_execution.json` records image ID, stage, and exit code. Workflow execution also records the orchestration script hash. Standalone test evaluation writes `container_evaluation.json`.

- Docker workflow: 12 core files + 1 container record = 13 files.
- Separate Docker training and test: 12 core files + 2 stage records = 14 files.
- Docker prediction: prints results without adding experiment files.

`compose.yaml` defines the model image build and an optional bind-mount training service. `make adoption-train-bind` requires host directory sharing. Default commands use copying and do not require that sharing configuration.

The team Compose service is `adoption-train`; the launcher explicitly selects `compose.yaml`. The root `Makefile` provides common entry points; `.env.example` shows optional Compose path settings. Defaults point to the repository's `results/petfinder_adoption/`; there is no external package import step.

## 6. Model prediction

[predict.py](../src/model-deploy/adoption_prediction/predict.py) reads the model bundle, checks feature order, selects a matrix row, rejects NaN/Inf, and predicts:

```python
bundle = joblib.load(args.model)
x = matrix[args.row:args.row + 1]
p_slow = float(bundle["model"].predict_proba(x)[0, positive_column])
```

Validation row 0 is the default. `RUN` selects the experiment directory; without it, the command selects `baseline_v1`. The script supports `--split` and `--row`; Docker Make examples use the default row.

This is matrix-based CLI inference, not an HTTP service. New raw profiles need the matching training-fitted preprocessor first. Raw CSV rows or photos cannot be passed directly to this model.

## 7. DVC files and GCS

```text
results/petfinder_adoption/preprocessing.dvc
results/petfinder_adoption/experiments/<run>.dvc
```

`dvc add` generates these small pointers for Git. Both Adoption pointers explicitly set `remote: adoption`. Actual files are stored in the DVC cache and remote. Pointers record content hashes, file counts, sizes, and relative paths.

Adoption uses one remote:

```text
gs://ac215-furcast/petfinder-adoption
```

GCS stores content-addressed objects; do not manually upload `.dvc` pointers to the bucket. Prepared data and each experiment have their own pointers but share the remote. Do not independently track both the experiments parent and its child directories.

After generating artifacts, use `make adoption-track RUN=<name>` to update the local DVC version. Uploading is a separate `make adoption-push` operation. Remote configuration does not establish that cloud synchronization has completed.

## 8. Commands

```bash
# Run from the repository root with an unused experiment name.
make adoption-workflow RUN=baseline_v2
make adoption-predict RUN=baseline_v2
```

The workflow command is equivalent to the following Docker launcher invocation. Choose one approach:

```bash
python3 src/ml-workflow/adoption_prediction/run_container.py \
  --stage workflow \
  --data-dir results/petfinder_adoption/preprocessing \
  --run-dir results/petfinder_adoption/experiments/baseline_v2
```

For separate stages, use `make adoption-train RUN=baseline_v3`, then `make adoption-evaluate-test RUN=baseline_v3`. Do not also run the full workflow against the same directory.

This executes train→validation→test inside Docker and includes the validation figure by default. See the [runbook](adoption_prediction_runbook_en.md) for separate-stage operations and DVC. Earlier layouts and formats are documented in [integration history](adoption_prediction_history_en.md).
