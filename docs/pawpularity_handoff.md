# Pawpularity: MS2 handoff

## Quick summary

The Photo Attractiveness Assessment prototype predicts **photo/profile engagement**
on the Pawpularity 1–100 scale. The saved baseline uses a frozen ImageNet
EfficientNet-B0 encoder and a train-only StandardScaler + Ridge head (alpha 10,000).
It is not a fine-tuned vision model. It uses pixels only, not manual photo attributes.

| Metric | Training-mean baseline | Frozen B0 + Ridge |
|---|---:|---:|
| Validation RMSE (primary, lower is better) | 21.3150 | 19.1481 |
| Validation MAE (lower is better) | 15.9283 | 14.0669 |
| Validation Spearman correlation | undefined (constant) | 0.3951 |
| Validation R² | — | 0.1928 |

The validation RMSE reduction is 10.17%. This is validation performance after
model selection, not a final test score. The test set has not been used for model
selection or prediction scoring. See [original execution report](reports/pawpularity/2026-10-19/REPORT.md)
and [original metrics](reports/pawpularity/2026-10-19/metrics.json).

## Data and splits

Version `pawpularity-v1-2026-10-16`: 9,912 labeled originals; 2,101 photos quarantined
as cross-source duplicate candidates, leaving 7,811 prepared photos. Split sizes
remain 4,689 train / 1,562 validation / 1,560 held-out test. Duplicate components
stay within one split. Animal/rescuer IDs and timestamps are unavailable, so this
is not guaranteed animal-independent or prospective validation.

The preprocessing validates schemas/labels, decodes images, computes pixel and
perceptual hashes, quarantines components linked to the earlier breed/adoption
sources, and exports deterministic 300×300 gray-letterboxed RGB JPEGs. Training
resizes the whole prepared photo to 224×224 with bicubic interpolation and uses
ImageNet normalization. No center crop or appearance-changing augmentation is used.
The eight unlabeled competition example photos do not enter the three labeled splits.

## Component locations

| Stage | Code | Data / output |
|---|---|---|
| Preprocessing | `src/data-processor/pawpularity/` | `results/pawpularity/delivery/` |
| Training / shared inference implementation | `src/model-training/pawpularity/` | `results/pawpularity/experiments/` |
| Inference entry | `src/model-deploy/pawpularity/predict.py` | JSON on stdout |
| Workflow / scoped Compose / DVC pipeline | `src/ml-workflow/pawpularity/` | explicit module paths |
| Cross-source reference fingerprints | preprocessing input | `results/pawpularity/reference/` |

Preprocessing and training each have their own `pyproject.toml`, `uv.lock` and
Dockerfile. The deploy wrapper uses the training environment and exact same
inference implementation. The scoped Compose file can be incorporated into the
team pipeline without overwriting other modules.

## Run from the repository root

With the real files restored at the paths above:

```bash
bash src/ml-workflow/pawpularity/run.sh validate
bash src/ml-workflow/pawpularity/run.sh verify
bash src/ml-workflow/pawpularity/run.sh predict --image /absolute/path/new_photo.jpg
# Optional new training; refuses to overwrite an existing experiment:
bash src/ml-workflow/pawpularity/run.sh train --output results/pawpularity/experiments/my_run
```

Inference requires `encoder.pt`, `head.npz` and `metrics.json`; verification also
requires the cached features and validation predictions. Both model hashes are
checked before inference. JSON keys are `pawpularity_prediction_raw`,
`display_score_1_100` and `meaning`. Display the result as an engagement score,
never an adoption probability. `--prepared` is only for existing 300×300 RGB
JPEGs from the frozen delivery, so they are not JPEG-encoded twice.

Optional module-only container command (requires Docker and the restored data):

```bash
docker compose -f src/ml-workflow/pawpularity/compose.yaml up --build --abort-on-container-failure
```

The new Compose paths were checked statically; this environment has no Docker
binary, so **the reorganized containers have not been executed here**. Historical
container results on the containerization branch used older source paths.
Wenhao should include this module in the latest unified run and capture runtime evidence.

## DVC and GCS

All Pawpularity pointers explicitly select remote `pawpularity` at
`gs://ac215-furcast/pawpularity`; the team's default and other remotes are unchanged.
The delivery pointer covers images, labels, frozen splits, manifests and audit files.
The model pointer covers the saved encoder/head, cached features, predictions and
verification. Data/model payloads and credentials stay out of Git.

The recovered original ZIP contains 20 files. Its directory hash is
`cb65bd2002527b5cde2c3c7e5ed15133.dir`; this differs from the older, augmented
21-file delivery pointer. The source ZIP SHA-256, prepared-image archive SHA-256,
training input hashes and split remain unchanged. This is a packaging change,
not a new model cohort. Reference fingerprints retain their previous DVC hash.

After installing DVC with its GCS extra and authenticating the authorized account
through Application Default Credentials, an uploader with these actual files runs:

```bash
dvc push results/pawpularity/delivery.dvc results/pawpularity/reference.dvc results/pawpularity/experiments/baseline_v1.dvc
# Other members, only after the upload has succeeded:
dvc pull results/pawpularity/delivery.dvc results/pawpularity/reference.dvc results/pawpularity/experiments/baseline_v1.dvc
```

On 2026-10-21 the real processed delivery and model were recovered, fully validated,
and pushed/pulled through an isolated local DVC remote with an empty consumer cache.
All 30 restored files matched by SHA-256. **This is not GCS upload evidence.**
The user confirmed that their Google account has bucket permission, but this
execution environment has no ADC credentials and its browser cannot open GCS.
A successful authenticated push and an independent fresh-cache GCS pull remain required.
Do not commit ADC files, service-account keys or `.dvc/config.local`.

The original 1,030,728,211-byte competition ZIP was recovered through the team's
Drive download on 2026-10-21. Its SHA-256 matches the source contract:
`6b57735ba5e6041c79b73833fff267db54e425134efbab42728e3025c712153c`.
It is tracked as `raw/pawpularity.zip.dvc`. The raw extraction and preparation
were executed successfully with the scoped DVC pipeline:

```bash
dvc repro src/ml-workflow/pawpularity/dvc.yaml:prepare
```

All 7,811 rebuilt photos and frozen label/input manifests match the earlier delivery.
See `docs/evidence/ms2/raw_rebuild_verification.json` and
`raw_rebuild_validation.json`. This establishes local reproducibility; GCS upload
of this archive still needs authenticated verification.

The script verifies its published SHA-256 before extraction. It does not invent
raw files or substitute synthetic data for a real-data run. Do not merge this
engagement target with PetFinder AdoptionSpeed or Austin LOS.

## Limitations and next experiment

Pawpularity reflects exposure and profile context as well as the photograph. It is
not objective beauty, adoption speed, LOS, or causal evidence for photo-editing advice.
Validation was used to choose Ridge alpha; bootstrap intervals from that same set
are exploratory. Pretraining overlap is unknown, animal identity is incomplete,
and the single split does not establish performance at US shelters. MAE remains
about 14 score points. A later fine-tuning experiment should keep the exact splits
and compare against this baseline before unlocking the test set.

## What was rechecked in this migration

See `docs/evidence/pawpularity/`: real 7,811-photo integrity validation, saved-model
metric/prediction agreement and local DVC fresh-cache round trip. Raw rebuilding and native HTTP inference were also verified under `docs/evidence/ms2/`.
No new Pawpularity training/test score or GCS upload is claimed. Docker verification
status is tracked in `docs/ms2_status_2026-10-21.md`.
