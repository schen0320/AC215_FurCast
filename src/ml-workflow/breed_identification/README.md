# Breed Identification ML workflow

Workflow orchestration for data audit, training, validation-based checkpoint selection,
held-out test evaluation, and error analysis. The canonical commands are implemented in
`breed_identification/pipeline.py` and `breed_identification/external_evaluate.py`; this
folder exposes the model-specific entry point and documentation. See
`docs/BREED_DIRECTORY_LAYOUT.md`.

```powershell
python src/ml-workflow/breed_identification/__main__.py --help
```

Data and model payloads are tracked by DVC under
`raw/breed_identification` and `results/breed_identification`. The shared Git
repository contains only `.dvc` pointer files and documentation.
