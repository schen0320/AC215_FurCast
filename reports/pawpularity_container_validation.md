# Pawpularity container integration — 2026-10-19

Pawpularity is now integrated into the default team runner. This report describes real data and model execution, not synthetic training.

## Implementation

- Dedicated Dockerfile with the unchanged photo-model branch pyproject.toml / uv.lock: Python 3.12, CPU torch 2.8.0 / torchvision 0.23.0. Official ImageNet B0 weights are cached during image build; runtime services have network disabled.
- Compose services: pawpularity-preprocess (original raw data to frozen prepared input), pawpularity (training or saved-model verification), pawpularity-predict (single-image inference).
- Default scripts/run_containers.sh includes Pawpularity. INCLUDE_PAWPULARITY=0 explicitly selects only the earlier components. Photo-only entry: scripts/run_pawpularity.sh.
- Training/reuse mode and source commit are saved in the photo container_run.json. Dedicated cache pointers preserve the other models’ reuse behavior.

## Real data reconstruction

The user-provided Drive file was the original 1,030,728,211-byte competition ZIP, not the processed/model package. The two cross-source fingerprint files from the existing starter exactly matched the preprocessing branch contract. Rebuilding with the original preprocessing code yielded the required 7,811 photos (4,689 train / 1,562 validation / 1,560 held-out test).

The entire photo ZIP matched SHA-256 5fe966d538969f897c31a6098f552810db6f58434be5fb5869fc1682afdfe923. All four model input files (image inputs, prepared manifest, train labels and validation labels) matched the original model branch hashes byte-for-byte.

An initial rebuild exposed an atomic-rename failure across /tmp tmpfs and the output bind mount. The adapter now places only the export temporary ZIP on the output filesystem via TMPDIR; the original preprocessing algorithm is unchanged. Original images remain temporary container files. The successful rebuild is artifacts/pawpularity-data-002.

[Rebuild hashes and source commit](pawpularity_data_rebuild.json), [preprocessing logs](pawpularity_preprocessing_run.txt).

## Real training and model checks

The integrated run artifacts/team-pawpularity-001 completed all seven services with exit 0. The prior three components reused saved models; Pawpularity trained using the original frozen EfficientNet-B0 + train-only StandardScaler + Ridge code.

| Validation metric | Constant baseline | Photo model |
|---|---:|---:|
| RMSE | 21.3150 | 19.1481 |
| MAE | 15.9283 | 14.0669 |
| R² | -0.0002 | 0.1928 |
| Spearman | undefined | 0.3951 |

Selected Ridge alpha: 10000. Relative RMSE improvement: 10.17%. Container RMSE differs from the original branch run by less than 1e-6 (expected CPU backend floating-point effects); the selected hyperparameter and reported precision reproduce.

- Original branch metadata guard tests: 4 passed inside the offline container.
- Saved-model verification passed: recomputed validation metrics, all cached predictions, and fresh inference on three validation photos. Maximum cached prediction difference: 7.11e-15; fresh predictions differed by less than 1e-4.
- Standalone reuse run artifacts/pawpularity-reuse-001 exited 0. Encoder, Ridge head, feature cache, validation predictions and metrics are byte-identical to the training run. No model fitting occurs.
- A fresh offline prediction container accepted an original photo and returned a raw/display score of 41.17948213260705. This is an example prediction, not an accuracy claim.
- Default command with no model-mode flags: artifacts/team-pawpularity-reuse-001 completed all seven services with exit 0. Base models and Pawpularity selected reuse automatically; photo encoder/head/metrics hashes remained identical. [Default-run statuses](pawpularity_default_reuse_status.txt).
- Compose configuration, shell syntax, Python compilation and git whitespace checks passed.

[Integrated statuses](pawpularity_integrated_status.txt), [integrated logs](pawpularity_integrated_run.txt), [model metrics](pawpularity_container_metrics.json), [saved-model checks](pawpularity_model_verification.json), [guard tests](pawpularity_container_tests.txt), [prediction output](pawpularity_prediction_example.json).

## Interpretation and remaining scope

The regression target is photo/profile engagement on a 1–100 scale, not adoption probability, objective aesthetics or a causal image-editing effect. Validation selected alpha; it is development evidence. The held-out test was not scored, and model training/verification did not open its label file. Unknown identity and pretraining overlaps remain as documented by the original authors.

The integration uses pinned branch snapshots, not a Git merge or push. Runtime data, images and model binaries remain under ignored artifacts/. A web/API photo-score feature and submission screenshots are separate from these CLI/container deliverables.

See [PAWPULARITY_CONTAINERS.md](../docs/PAWPULARITY_CONTAINERS.md) for default, standalone, retraining, raw-input rebuild and prediction commands.
