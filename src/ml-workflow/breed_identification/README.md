# Breed Identification ML workflow

Workflow orchestration for data audit, training, validation-based checkpoint selection,
held-out test evaluation, and error analysis. `pipeline.py` runs the model workflow and
`external_evaluate.py` scores the labeled external-photo set. See
`docs/breed_identification_input_output.md`.

```powershell
python src/ml-workflow/breed_identification/__main__.py --help
```

Data and model payloads are tracked by DVC under
`raw/breed_identification` and `results/breed_identification`. The shared Git
repository also tracks reports, while the external evaluation photos are DVC-managed.
