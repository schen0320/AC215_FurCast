# Breed Identification ML workflow

One-command audit, preprocessing contract, training, validation selection,
held-out test evaluation, and error-analysis orchestration.

```powershell
python src/ml-workflow/breed_identification/__main__.py --help
```

Data and model payloads are tracked by DVC under
`raw/breed_identification` and `results/breed_identification`. The shared Git
repository contains only `.dvc` pointer files and documentation.
