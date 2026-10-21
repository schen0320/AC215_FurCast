# Breed Identification model training

EfficientNet-B3 transfer learning, validation-based model selection, held-out
test evaluation, and error analysis for 37 Oxford-IIIT Pet breeds.

The service entry point delegates to the reviewed top-level
`breed_identification` package, preserving the already validated Docker/API
contract while exposing the same model-specific layout as the other team
components.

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
