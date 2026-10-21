# Executed Pawpularity photo baseline — 2026-10-19

A real photo-only model was trained and evaluated. The selected model reduces
validation RMSE by **10.17%** relative to predicting the
training-set mean for every photo. This is development validation performance,
not a final held-out test result or an adoption-probability accuracy claim.

| Model | Validation RMSE ↓ | Validation MAE ↓ | Spearman ↑ |
|---|---:|---:|---:|
| Training-mean constant (37.8004) | 21.3150 | 15.9283 | undefined (constant) |
| Frozen EfficientNet-B0 + Ridge | 19.1481 | 14.0669 | 0.3951 |

Scores and errors are on the original 1–100 Pawpularity scale. Selected-model
validation R² is 0.1928. Clipping predictions to 1–100 did not change these
metrics for this validation run. The mean absolute error is still about 14 points;
this is a useful starting baseline, not a precise or deployment-validated score.

## What actually ran

- Recovered and SHA-256-verified the existing real processed delivery; no synthetic
  samples were used for model training.
- Data version: `pawpularity-v1-2026-10-16`. Training: 4,689 photos. Validation: 1,562.
  The 1,560 held-out test photos were not scored, and their label file was not read.
- ImageNet `EfficientNet_B0_Weights.IMAGENET1K_V1`, frozen and in evaluation mode;
  1,280-dimensional image embeddings. No backbone fine-tuning or manual attribute inputs.
- Whole-image 224×224 bicubic resize of prepared 300×300 letterboxed JPEGs,
  then ImageNet normalization. No random crops or appearance-changing augmentation.
- StandardScaler fitted on training features only; Ridge fitted on training
  targets only. The validation set selected alpha from five prespecified choices.
- Selected alpha: 10000. Selection criterion: raw validation RMSE.
- CPU, four PyTorch threads, batch size 32, no multiprocessing data-loader workers.
  Final locked-environment training and evaluation took 116.0 seconds,
  excluding dependency setup and verification.
- `uv sync --locked` succeeded. The final full run used `uv run --frozen` and matches
  the first exploratory run's metrics. See `training_environment.json` and the migrated `src/model-training/pawpularity/uv.lock`.
- Initial multiprocessing data loading was blocked by the execution environment;
  restarting with `--workers 0` resolved it. Before final reproduction, inference
  was adjusted to use the same float32 standardization as sklearn 1.8.

## Prespecified comparison

| Ridge alpha | Train RMSE | Validation RMSE | Validation MAE |
|---:|---:|---:|---:|
| 1 | 15.1165 | 21.7357 | 16.4282 |
| 10 | 15.1172 | 21.6506 | 16.3501 |
| 100 | 15.1667 | 21.0325 | 15.7831 |
| 1000 | 15.8795 | 19.5993 | 14.4584 |
| 10000 | 17.4093 | 19.1481 | 14.0669 |

The selected alpha is the upper end of this small grid; it is not claimed to be a
global optimum. The lower-regularization models overfit more strongly.
The exploratory paired duplicate-group bootstrap interval for model-minus-constant
RMSE is [-2.671,
-1.625]. Because the same validation
set selected alpha, this interval is descriptive, not independent confirmation.

## Data and interpretation limits

Pawpularity is a normalized photo/profile engagement target. The product feature
may be called Photo Attractiveness Assessment, but this model does not measure
objective beauty, adoption speed, LOS, or the causal benefit of editing a photo.
The labels can reflect profile exposure and context beyond the photograph.

Frozen metadata guards prevent known duplicate components from crossing splits.
Animal identity and chronology are unavailable, so this is not guaranteed
animal-independent or prospective validation. External ImageNet pretraining
image overlap has not been audited.

## Reproduce and use

Follow [the module README](../../../pawpularity_handoff.md). `metrics.json` includes the exact
training-script, source-manifest, photo-archive, checkpoint and prediction hashes.
`training.log` records every candidate. `verification.json` records checks of the
exported model and recomputed validation metrics. Four metadata guard tests cover
no test-label dependency, cross-split duplicate groups, wrong label IDs and invalid
scores; these tests use synthetic fixtures only.

The recovered model bundle contains `encoder.pt`, `head.npz`, `metrics.json`,
`features.npz`, validation predictions and checks. The historical execution log
is archived beside this report as `training.log`. Dataset images,
row-level labels and model binaries are not committed to GitHub. The bundle is a
training/inference handoff, not a deployed service, Docker image or configured DVC
remote. The next modeling experiment can fine-tune B0 on a GPU and compare against
this exact validation baseline, keeping the held-out test locked until selection
is complete.
