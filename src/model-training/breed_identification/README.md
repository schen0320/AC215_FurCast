# Breed Identification model training

EfficientNet-B3 transfer learning, validation-based model selection, held-out
test evaluation, and error analysis for 37 Oxford-IIIT Pet breeds.

The implementation lives in this model-specific component directory, following
the same layout as the Austin LOS contribution:

- `model.py` — EfficientNet-B0/B3 architecture and transfer-learning setup.
- `train.py` — training, validation-based checkpoint selection, and history.
- `evaluate.py` — held-out Top-1, Top-3, Macro F1, and confusion matrix.
- `error_analysis.py` — per-image mistakes and frequent confusion pairs.
- `pyproject.toml` — component dependency declaration; the CPU container has its own locked `uv.lock`.
- `../../../tests/breed_identification/` — model/data/API contract tests.

The root package extends Python's import path across the component directories so
existing `breed_identification.*` imports remain stable. See
`docs/BREED_DIRECTORY_LAYOUT.md` for the full mapping.

```powershell
python src/model-training/breed_identification/__main__.py --help
```

Inputs:

- JPEG pet images restored by DVC
- fixed `image_splits.csv` with train, validation, test, and excluded rows
- ImageNet-pretrained EfficientNet-B3 initialization

Outputs:

- best validation-selected checkpoint (written to the chosen output folder; the frozen product checkpoint is under `breed_identification/artifacts/oxford_b3_v1/`)
- class names, configuration, provenance, and training history
- Top-1 accuracy, Top-3 accuracy, Macro F1, confusion matrix, and error report
