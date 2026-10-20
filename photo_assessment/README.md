# Pawpularity photo assessment baseline

**Executed 2026-10-19:** validation RMSE **19.1481**, versus **21.3150** for the
training-mean baseline (10.17% lower). The held-out test is untouched.
See the [run report](results/2026-10-19/REPORT.md) and machine-readable metrics.

This module trains a **photo-only engagement-score predictor** on FurCast's frozen
`pawpularity-v1-2026-10-16` delivery. It uses an ImageNet-pretrained EfficientNet-B0
encoder with frozen weights, then fits a train-only StandardScaler and Ridge head.
It does **not** fine-tune the convolutional network. Pawpularity is a photo/profile
engagement proxy, not adoption probability, objective beauty, or evidence that an
image edit will increase adoptions.

## Run

Download the authorized `FurCast_Pawpularity_Processed_2026-10-16.zip` delivery and
extract it. `BUNDLE` below is its `FurCast_Pawpularity_Processed_v1` directory; leave
the nested `Pawpularity_Photos_300.zip` intact. Do not add data or model weights to Git.

From this directory, using Python 3.12 and uv:

```bash
uv sync --locked
OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4 uv run --frozen python pawpularity_baseline.py train \
  --bundle /absolute/path/FurCast_Pawpularity_Processed_v1 \
  --output /absolute/path/new_experiment --threads 4 --workers 0 --batch-size 32
```

The first training run downloads official ImageNet weights (~21 MB). Linux uses
the CPU PyTorch wheel index. No GPU, DVC server, or cloud account is required for
this baseline. An existing output directory is rejected to preserve experiments.

The script verifies the frozen photo archive and every train/validation image
against the manifest, rejects overlapping duplicate groups, and joins targets by
ID. It opens only `labels_train.csv` and `labels_validation.csv`. The 1,560-row
held-out test set stays unused. Counts are intentionally fixed: a new data version
requires review, rather than silently reusing these results.

## Method and evaluation

- 4,689 training photos and 1,562 validation photos; fixed original split.
- Full letterboxed 300×300 photo resized to 224×224 with bicubic interpolation,
  then ImageNet normalization. No center crop, color manipulation, or augmentation.
- 1,280 frozen image features; train-only feature standardization.
- Fixed Ridge alpha grid: 1, 10, 100, 1,000, 10,000. Select by validation RMSE.
- Report all candidates and the training-mean constant baseline on the same
  validation set. Primary metrics use raw predictions; clipping to 1–100 is
  reported separately and is not tuned.
- Paired group-bootstrap error differences are exploratory: this same validation
  set selected alpha, so they are not independent confirmation of performance.
- No manual photo attributes, IDs, filenames, split markers, or adoption labels
  enter the model. Unknown animal identities may still cross splits. ImageNet
  pretraining overlap is unknown; this run does not audit that external corpus.

## Outputs and inference

`metrics.json` records versions, hashes, parameters, every candidate, and metrics.
`encoder.pt` plus `head.npz` are the deployable model; `features.npz` caches the
extracted train/validation features for further experiments.
`validation_predictions.csv` contains per-photo validation predictions and labels
and is kept out of Git. The console output is the training log.

```bash
uv run --frozen python pawpularity_baseline.py predict \
  --artifacts /absolute/path/new_experiment --image /absolute/path/new_photo.jpg
```

New photos receive the original EXIF/RGB/300×300 gray-letterbox/JPEG-quality-90
preparation before model input. Use `--prepared` only for an already-prepared
300×300 RGB JPEG from the frozen dataset, to avoid a second JPEG encoding.
Inference loads local weights and needs no download. Model hashes are checked
against `metrics.json`. The CLI returns both the raw regression value and a
display value clipped to 1–100; this score must not be shown as a probability.

```bash
uv run --frozen python -m unittest test_data_guards.py
uv run --frozen python verify_saved_model.py \
  --artifacts /absolute/path/new_experiment \
  --bundle /absolute/path/FurCast_Pawpularity_Processed_v1
```

These tests use small synthetic tables solely to check split/label guards; actual
model fitting uses the real recovered delivery. See `results/` for the executed run.
The saved-model check recomputes the recorded validation metrics and all cached
predictions, then checks fresh CLI inference on the first three validation photos.

Official architecture/weight reference:
https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.efficientnet_b0.html
The full-image resize deliberately differs from the weight's default center crop.
