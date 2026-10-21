# Adoption Training Component: Execution Evidence

Date: 2026-10-17. Scope: prepared PetFinder matrices → validation → baseline training → evaluation → artifacts. No data collection, preprocessing, GCS staging, Vertex AI submission, or serving was implemented in this change.

## Implementation

- Template-aligned `src/model-training/` component with English code comments and documentation.
- `pyproject.toml` and `uv.lock`; Python 3.12.14 and uv 0.12.9 base images pinned by digest.
- CLI code separated into data-contract checks, metrics, training, and reporting.
- One-command Docker launcher: `make adoption-train`. Optional uv entry: `make adoption-train-local`.
- Nine frozen prepared files are copied unchanged into a temporary container. Results are exported to the host; the temporary container is removed.
- Default inputs: `Data_ingestion_and_preprocessing/FurCast_Data_Starter/results/petfinder_adoption/`.
- SHA-256 checks, matrix/label alignment, legal target values, finite features, and cross-split identity-group isolation fail explicitly.
- Convergence warnings fail the run. Each run records status, input/source hashes, package versions, parameters, logs, metrics, a fitted model, and diagnostic plots.

## Runs actually completed

| Execution | Run ID (UTC) | Result |
|---|---|---|
| Local uv / macOS arm64 / Python 3.12.14 | 20261017T053911052021Z | Succeeded |
| Docker / Linux aarch64 / Python 3.12.14 | 20261017T054756085187Z | Succeeded, exit code 0 |

Container image ID at the successful run: `sha256:d51ca2307c8513d5ac50d64a4ac48fa25499061c337dd982720657b4ba5081af`.

Snapshot: `318c68365c25ef7d6000e4f0ae2d9fe0f3ce387688b71d72dc7a4232ed19fdfd`.

The nine source input hashes were checked again after the run and were unchanged. The training image contains code and dependencies, not PetFinder input data.

The initial direct Compose bind mount failed with `stat /host_mnt/Volumes/APFS/...: not a directory`. The host path exists, but Docker Desktop could not access it through that mount. The default launcher now uses Docker copy operations and was executed successfully. `make adoption-train-bind` remains optional for hosts with working directory sharing; it is not claimed to work on this machine.

## Data and experiments

The frozen training set has 6,931 rows and 290 columns; validation has 2,311 rows and the same column order. The binary target is `AdoptionSpeed in {3,4}`. The training positive rate is 48.69%. Fields, cohort, and group splits are unchanged from the prepared Starter snapshot.

Models: Dummy prior and Logistic Regression with C=0.1, 1, 10; lbfgs, max_iter=2000, tol=1e-6, seed 215, no class weighting. Fit training rows only. Select maximum validation Average Precision; choose a separate flag threshold by maximum validation F1. Top-20% ranking is independent of that threshold.

| Model | AP | ROC-AUC | Brier | Precision@20% | Recall@20% | F1@0.5 |
|---|---:|---:|---:|---:|---:|---:|
| Dummy prior | 0.4868 | 0.5000 | 0.2498 | 0.4428 | 0.1822 | 0.0000 |
| Logistic C=0.1 | 0.6169 | 0.6312 | 0.2363 | 0.6847 | 0.2818 | 0.5546 |
| Logistic C=1 | 0.6100 | 0.6235 | 0.2382 | 0.6717 | 0.2764 | 0.5572 |
| Logistic C=10 | 0.5949 | 0.6162 | 0.2426 | 0.6587 | 0.2711 | 0.5563 |

Dummy has tied scores; its top-K numbers reflect seeded random tie-breaking, not useful ranking.

Selected model: **C=0.1**. AP improves by approximately 0.1301 over the prior. Stronger regularization wins this small sweep; this supports retaining a simple baseline, not a causal claim about errors.

- Top 20%: 463 reviewed, 317 slow profiles found, out of 1,125 actual slow profiles.
- F1-selected threshold: 0.323809254042; F1: 0.660848.
- That threshold flags 2,083 / 2,311 profiles (90.13%), so it does not implement a 20% review budget.
- The test split was **not evaluated**. Test identity metadata and file hashes were checked; test features/targets did not guide fitting or model selection.

## Example input → output

Input: existing validation matrix row 0, shape `(1, 290)`. Target: `AdoptionSpeed=2`, hence `y_true=0`.

```text
p_slow = 0.401999568335608
predicted_slow at threshold 0.5 = 0
predicted_slow at selected threshold 0.323809254042 = 1
```

The exported model reproduces the stored validation predictions after reloading. It consumes prepared matrices; raw-profile serving also needs the data team's matching fitted transformer.

## Verification

- 14 component tests passed on local Python and inside the training container.
- All 27 existing repository tests passed with canonical `TMPDIR=/private/tmp`.
- Container vs local selected-model probabilities: maximum absolute difference `3.5141011378581055e-08`.
- Container vs prior saved Colab probabilities: maximum absolute difference `2.5576103068747358e-08`.
- Reloaded container model vs exported predictions: agreement within absolute tolerance `1e-12`.
- Real failure-path check: a temporary copy with one whitespace change in `feature_names.json` was rejected by checksum verification. The container exited 1, the launcher exported its failure log/manifest, and no model was produced. Original inputs were not changed.
- Diagnostic PNG was visually inspected: PR curves, calibration, and review-budget panels are readable.

The artificial convergence-failure test intentionally logs an error; the test passes when the error stops training and records `status=failed`.

## Actual training log excerpt

```text
2026-10-17 05:47:56,097 INFO Validating prepared inputs: /data
2026-10-17 05:47:56,120 INFO Inputs valid: train=(6931, 290), validation=(2311, 290); test targets remain unused
2026-10-17 05:47:56,120 INFO Training dummy_prior on 6931 rows
2026-10-17 05:47:56,123 INFO dummy_prior: AP=0.4868, P@20%=0.4428, R@20%=0.1822
2026-10-17 05:47:56,123 INFO Training logistic_C0.1 on 6931 rows
2026-10-17 05:47:56,146 INFO logistic_C0.1: AP=0.6169, P@20%=0.6847, R@20%=0.2818
2026-10-17 05:47:56,146 INFO Training logistic_C1 on 6931 rows
2026-10-17 05:47:56,201 INFO logistic_C1: AP=0.6100, P@20%=0.6717, R@20%=0.2764
2026-10-17 05:47:56,201 INFO Training logistic_C10 on 6931 rows
2026-10-17 05:47:56,300 INFO logistic_C10: AP=0.5949, P@20%=0.6587, R@20%=0.2711
2026-10-17 05:47:56,454 INFO Selected logistic_C0.1; F1 threshold=0.323809 flags 90.1% of validation profiles
2026-10-17 05:47:56,454 INFO Top 20%: 463 reviewed, 317 slow cases found out of 1125
2026-10-17 05:47:56,454 INFO SUCCESS: /outputs/petfinder_20261017T054756085187Z
```

## Artifacts and next decisions

Local complete artifacts: `outputs/adoption_training/petfinder_20261017T054756085187Z/`. These include individual predictions and a fitted model and remain ignored by Git. The aggregate evidence in this report is suitable for the repository.

1. Coordinate the versioned input contract with the preprocessing owner; do not refit encoders or reshuffle splits in training.
2. Compare CatBoost on the same cohort and allowed original fields to isolate model effects. Keep current logistic regression as the reference.
3. Decide review capacity independently of the maximum-F1 flag rule. Investigate probability calibration if numerical probabilities will be interpreted operationally.
4. Freeze the design before scoring the reserved test; use group-aware uncertainty later. Current validation scores reflect model/threshold selection and are not final unbiased test scores.
5. Later stage the same versioned files from GCS and invoke this container from Vertex AI Pipelines. Neither cloud integration nor production prediction is implemented yet.

Limitations: single-pet curated cohort; group isolation does not establish future/temporal generalization; field-time provenance remains unverified; a large connected group dominates part of the held-out test. The notebook remains a standalone Colab experiment record, while this component is the local/container entry point.

This completes the training-side deliverables requested here, not the entire team Milestone 2 submission. See the [Chinese walkthrough](../docs/ADOPTION_TRAINING_LOCAL_ZH.md) and [course requirements](https://harvard-iacs.github.io/2026-AC215/milestone2/).
