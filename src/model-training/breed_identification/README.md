# Breed Identification

This module predicts one of the 37 cat and dog breeds in the Oxford-IIIT Pet
Dataset. The product checkpoint is
`results/breed_identification/experiments/product_v1/best_model.pth`: an ImageNet-pretrained EfficientNet-B3
with a 37-class Oxford head. Stanford Dogs remains a separate experiment and is
not combined with this model.

## Dataset and results

The frozen Oxford manifest contains 7,349 rows. Twenty-eight duplicate
candidates are excluded, leaving 7,321 images: 2,922 for training, 730 for
validation, and 3,669 for testing. All 37 classes appear in each split. The
data checks verify image decoding, class coverage, duplicate IDs, and
cross-split file/pixel hashes. The original image archive is distributed
separately; the manifest and image hashes are included here to identify the
expected data version.

| Model | Validation Top-1 | Test Top-1 | Test Top-3 | Test Macro F1 |
|---|---:|---:|---:|---:|
| Corrected B0 baseline | 94.66% | 92.53% | 99.37% | 92.40% |
| Corrected B3 product model | 96.85% | 93.84% | 99.32% | 93.80% |

On the Oxford test split, B3 predicts the exact breed for 3,443/3,669 images;
the correct breed appears in its top three for 3,644/3,669 images. These are
development-set results, not a never-before-seen blind test: the test split was
examined during development when comparing B0, B3, and fine-tuning candidates.
Future tuning should use only train/validation data and a separate final
evaluation set.

The model is closed-set: it always ranks Oxford's 37 breeds and cannot reliably
identify mixed-breed animals, unknown breeds, or shelter photos. The UI marks a
prediction as `Possibly mixed breed / uncertain` when Top-1 confidence is below
65% or the Top-1/Top-2 margin is below 20 percentage points. This is a
human-review heuristic, not a pedigree or mixed-breed detector. Staff should
confirm or edit the suggested attributes.

The 2026-10-18 re-evaluation reproduced the B3 metrics. Per-image predictions,
the confusion matrix, 226 errors, and example images are in
`docs/reports/breed_identification/oxford_test_v1/`. `docs/reports/breed_identification/baseline_b0_v1/` contains
historical B0 records only; it is not a second product checkpoint.

## External photo evaluation

The Commons-derived external collection contains 95 retained photos; 86 are
eligible for scoring after excluding four out-of-class photos, four possible
Oxford duplicates, and one duplicate within the external collection. On those
86 photos, the model achieved Top-1 88.37% (76/86), Top-3 97.67% (84/86), and
Macro F1 87.55%. An earlier 87-photo count double-counted a Russian Blue and
has been corrected. The detailed report, predictions, source attribution,
licenses, and exclusion reasons are under
`docs/reports/breed_identification/external_commons_v1/`.

This is a small convenience sample (one to three photos per class), not a
representative shelter test set. Labels were inferred from Commons titles,
descriptions, or categories and were not pedigree-verified. Perceptual-hash
checks can detect likely duplicates but cannot prove independence from
ImageNet pretraining data. The external photos were not used to change model
weights or tune thresholds; if they are used for future model changes, this set
must no longer be described as an untouched holdout.

## Environment

From the repository root, install the Breed module's locked dependencies with
`uv`:

```powershell
uv sync --project .\src\model-training\breed_identification --frozen
$env:PYTHONPATH = "src/model-training;src/data-processor;src/model-deploy;src/ml-workflow"
uv run --project .\src\model-training\breed_identification python -m unittest discover -s src\model-training\breed_identification\tests -v
```

Python 3.12–3.13 is supported. CPU inference is available; GPU is recommended
for B3 training. Checkpoint, dataset, and dependency hashes are recorded in
`results/breed_identification/experiments/product_v1/provenance.json`.

Do not put developer-specific absolute paths in code or committed
configuration. Set `OXFORD_IMAGE_ROOT` to the extracted Oxford image root and
`TORCH_CACHE_DIR` to the local model cache. Containers mount these as
`/data/oxford` and `/cache/torch`, respectively. Write generated outputs to a
new caller-selected directory.

## Predict one photo

```powershell
uv run --project .\src\model-training\breed_identification python -m breed_identification.predict `
  --image ".\path\to\pet.jpg" `
  --checkpoint ".\results\breed_identification\experiments\product_v1\best_model.pth" `
  --json
```

The JSON includes model and dataset versions, the assessment, the Top-3
ranked breed candidates and probabilities, the uncertainty reason, Top-1
margin, and model SHA-256. Probabilities are uncalibrated softmax scores, not
pedigree probabilities.

## API handoff

Start the minimal FastAPI service locally:

```powershell
uv run --project .\src\model-training\breed_identification uvicorn breed_identification.api:app --host 127.0.0.1 --port 8000
```

`POST /predict-breed` accepts a `multipart/form-data` field named `file`,
with a JPEG or PNG image (maximum 8 MB and 20 megapixels), and returns the
prediction JSON. Invalid images return HTTP 400, oversized images 413, and
unsupported file types 415. `GET /health` reports the model version. A backend
should initialize one `BreedPredictor` at startup and reuse it for requests;
the browser does not need the checkpoint or training code.

The model API and deployment code are in
`src/model-deploy/breed_identification/`; preprocessing, training, and
workflow code are in their corresponding `src/*/breed_identification/`
directories. The Breed Dockerfile is `src/model-training/breed_identification/Dockerfile`.
Shared Compose files, root launchers, and the unified app are team-level
integration work and are intentionally not changed by this Breed-only
contribution.

## Reproduce training and evaluation

Set the image root and cache paths for your environment, then run from the
repository root. Use a new output directory; training refuses to overwrite an
existing `best_model.pth`.

```powershell
$env:PYTHONPATH = "src/model-training;src/data-processor;src/model-deploy;src/ml-workflow"
$manifest = ".\results\breed_identification\preprocessing\splits_v1\image_splits.csv"
$images = $env:OXFORD_IMAGE_ROOT
$model = ".\results\breed_identification\experiments\product_v1\best_model.pth"
$output = ".\artifacts\breed-local-run"
$torchCache = $env:TORCH_CACHE_DIR

uv run --project .\src\model-training\breed_identification python -m breed_identification.smoke_test `
  --manifest $manifest --image-root $images --model efficientnet_b3

uv run --project .\src\model-training\breed_identification python -m breed_identification.train `
  --manifest $manifest --image-root $images --output-dir "$output\training" `
  --torch-cache $torchCache --model efficientnet_b3 --epochs 5 `
  --batch-size 8 --learning-rate 0.001

uv run --project .\src\model-training\breed_identification python -m breed_identification.evaluate `
  --manifest $manifest --image-root $images --checkpoint $model `
  --output-dir "$output\evaluation" --batch-size 8

uv run --project .\src\model-training\breed_identification python -m breed_identification.error_analysis `
  --manifest $manifest --image-root $images --checkpoint $model `
  --output-dir "$output\evaluation"
```

`evaluate` writes test metrics, the 37-class report, confusion matrix, and
per-image predictions. `error_analysis` summarizes the 226 errors, common
confusions, and example images. It checks that the checkpoint and manifest
hashes match.

The full local workflow is also available as one module command:

```powershell
uv run --project .\src\model-training\breed_identification python -m breed_identification.pipeline `
  --image-root $env:OXFORD_IMAGE_ROOT --torch-cache $env:TORCH_CACHE_DIR `
  --output-dir ".\artifacts\breed-pipeline-run" --model efficientnet_b3 `
  --epochs 5 --batch-size 8
```

It validates the frozen manifest and 7,321 active images, applies training
augmentation and fixed validation preprocessing, selects weights by validation
Top-1, evaluates the test split, and runs error analysis. The `--smoke` option
uses only two training batches and one validation batch; it is a code-path
check and does not produce final metrics. The existing product checkpoint is
the previously trained and re-evaluated B3 model; a new full five-epoch run has
not been performed after the latest code changes.

To replay the external photo evaluation without downloading data or using an
LLM, select a new output directory:

```powershell
uv run --project .\src\model-training\breed_identification python -m breed_identification.external_evaluate `
  --output-dir .\results\breed_identification\experiments\external_eval_replay
```

The evaluator validates photo and manifest hashes, applies EXIF orientation
and image preprocessing, predicts from pixels, then reads labels only for
scoring. File names and labels are not passed to the model. The real API/UI
verification evidence is in `docs/evidence/breed_identification/`.

## DVC assets

Git tracks small DVC pointers; the Oxford archive, prepared images, frozen
splits, and model payload are stored in the team GCS bucket. See
`docs/breed_identification_data_versioning.md` for the Breed-specific remote and commands. Never
commit service-account JSON, OAuth tokens, or other credentials.
