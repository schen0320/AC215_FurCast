# Breed Identification deployment

Inference and FastAPI deployment for the validation-selected B3 model. This directory
contains `predict.py` (Top-3 and uncertainty assessment) and `api.py` (HTTP contract:
`GET /health`, `POST /predict-breed`). The old standalone upload page was removed;
the staff UI is the React app in `src/frontend-app/my-app`, which reaches breed
predictions through the BFF and the Module API.
The root package keeps the established
`breed_identification.*` imports stable; see `docs/breed_identification_input_output.md`.

From the repository root, set the shared source namespace and install the
locked model-training environment:

```powershell
$env:PYTHONPATH = "src/model-training;src/data-processor;src/model-deploy;src/ml-workflow"
uv sync --project .\src\model-training\breed_identification --frozen
```

Single-photo prediction:

```powershell
python src/model-deploy/breed_identification/__main__.py --help
```

API/UI:

```powershell
uv run --project .\src\model-training\breed_identification uvicorn breed_identification.api:app --host 127.0.0.1 --port 8000
```

The API accepts one JPEG or PNG and returns the Top 3 breed candidates,
uncertainty fields, model version, and model checksum. Softmax scores are not
pedigree probabilities, and staff confirmation is required.
