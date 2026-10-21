# Breed Identification model training

EfficientNet-B3 transfer learning, validation-based model selection, held-out
test evaluation, and error analysis for 37 Oxford-IIIT Pet breeds.

The shared code currently lives in the canonical `breed_identification/` package;
this folder is the model-specific entry point, following the same layout used by
the other team components. The implementation files are:

- `breed_identification/model.py` — EfficientNet-B0/B3 architecture and transfer-learning setup.
- `breed_identification/train.py` — training, validation-based checkpoint selection, and history.
- `breed_identification/evaluate.py` — held-out Top-1, Top-3, Macro F1, and confusion matrix.
- `breed_identification/error_analysis.py` — per-image mistakes and frequent confusion pairs.
- `breed_identification/tests/` — model/data/API contract tests.

The wrapper below delegates to the canonical package so training and inference do not
drift into separate copies. See `docs/BREED_DIRECTORY_LAYOUT.md` for the full mapping.

```powershell
python src/model-training/breed_identification/__main__.py --help
```

Inputs:

- JPEG pet images restored by DVC
- fixed `image_splits.csv` with train, validation, test, and excluded rows
- ImageNet-pretrained EfficientNet-B3 initialization

Outputs:

- best validation-selected checkpoint
- class names, configuration, provenance, and training history
- Top-1 accuracy, Top-3 accuracy, Macro F1, confusion matrix, and error report
