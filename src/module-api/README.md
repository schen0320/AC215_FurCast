# FurCast module APIs (local)

This separate service exposes the maintained inference CLIs without combining
incompatible model dependencies into one environment. It does not change Austin's
Cloud Run service or the existing Breed and photo demo services.

| Method | Route | Input | Output |
| --- | --- | --- | --- |
| POST | `/predict/adoption-speed` | JSON `{"split":"validation","row":0}` | `split`, `matrix_row`, `p_slow`, `threshold`, `predicted_slow` |
| POST | `/predict/pawpularity` | Multipart `file`: JPEG/PNG | `pawpularity_prediction_raw`, `display_score_1_100`, `meaning` |
| POST | `/predict/breed` | Multipart `file`: JPEG/PNG | Model metadata, `assessment`, top-3 `predictions` |
| GET | `/health` | None | Process liveness only; does not indicate model readiness |

Adoption Speed accepts an index into the saved preprocessed matrix, **not raw
animal information**. Feature order is checked by the existing inference CLI.
The public API accepts train/validation splits and intentionally rejects the
held-out test split. `p_slow` refers to the PetFinder slow-adoption target, not
Austin's next-30-day probability. Pawpularity measures photo/profile engagement.
Breed scores are closed-set classifier scores; preserve its uncertainty message.
Images are limited to 8 MiB and 20 million pixels and temporary uploads are
removed after inference, including errors. Unknown/unavailable model artifacts,
missing environments, and out-of-range matrix rows return generic HTTP 503;
worker timeouts return 504. Schema errors return 422, invalid image bytes 400,
unsupported types 415, and oversized images 413.

## Run locally

From the repository root, install the API and each model's environment:

```bash
uv sync --locked --project src/module-api --python 3.12
uv sync --locked --project src/model-training/adoption_prediction
uv sync --locked --project src/model-training/pawpularity
uv sync --locked --project src/model-training/breed_identification
```

Restore each model's trusted artifacts and Adoption Speed's prepared matrix
using the existing module's DVC/runbook instructions before real inference.
Defaults are:

- Adoption: `results/petfinder_adoption/experiments/baseline_v1/models/baseline_model.joblib`
  and `results/petfinder_adoption/preprocessing/`.
- Pawpularity: `results/pawpularity/experiments/baseline_v1/`.
- Breed: `results/breed_identification/experiments/product_v1/best_model.pth`.

Override paths using `ADOPTION_MODEL_PATH`, `ADOPTION_DATA_DIR`,
`PAWPULARITY_MODEL_DIR`, or `BREED_MODEL_PATH`. By default each worker uses its
training directory's `.venv/bin/python`; overrides are
`ADOPTION_PREDICTION_PYTHON`, `PAWPULARITY_PYTHON`, `BREED_IDENTIFICATION_PYTHON`.

```bash
uv run --locked --project src/module-api uvicorn app:app --app-dir src/module-api \
  --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001/docs to try all three routes interactively, or:

```bash
curl -sS http://127.0.0.1:8001/predict/adoption-speed \
  -H 'Content-Type: application/json' -d '{"split":"validation","row":0}'
curl -sS http://127.0.0.1:8001/predict/pawpularity -F 'file=@/absolute/path/pet.jpg'
curl -sS http://127.0.0.1:8001/predict/breed -F 'file=@/absolute/path/pet.jpg'
```

Workers load models per request and have a 120-second timeout. This adapter is
for local verification, not a deployed multi-user service. Real model loading
may be slow. The server binds to localhost; no cloud authentication or deployment
is added here.

## Tests

```bash
PYTHONPATH=src/module-api uv run --locked --project src/module-api \
  python -m unittest discover -s src/module-api/tests -p 'test_unit.py' -v
PYTHONPATH=src/module-api uv run --locked --project src/module-api \
  python -m unittest discover -s src/module-api/tests -p 'test_integration.py' -v
```

Unit tests cover all three CLI adapters, input validation, JSON failures and
error mapping. Integration tests exercise ASGI HTTP requests, multipart decoding,
temporary-file lifecycle, the production CLI adapter, and a real subprocess.
`fixture_worker.py` supplies deterministic model outputs to isolate the HTTP
contract from large trained artifacts. These tests do not verify learned weights,
model environment compatibility, model quality, or cloud deployment. Use the
interactive requests above after restoring artifacts to verify actual models.
