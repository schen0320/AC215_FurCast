# Breed Identification deployment

Inference and FastAPI/UI deployment for the validation-selected B3 model. This directory
contains `predict.py` (Top-3 and uncertainty assessment) and `api.py` (HTTP contract).
The English upload page lives in
[`src/frontend-app/breed-identification.html`](../../frontend-app/breed-identification.html)
and is served by the API at `/`. It posts images to the same-origin
`/predict-breed` endpoint; open it through the API server, not via `file://`.
Both Breed Dockerfiles include this shared frontend file. The Pawpularity
page remains separate in `src/frontend-app/index.html`.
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
