# Breed Identification deployment

Inference and FastAPI/UI deployment for the validation-selected B3 model. The canonical
implementation is `breed_identification/predict.py` (Top-3 and uncertainty assessment),
`breed_identification/api.py` (HTTP contract), and `breed_identification/static/`
(English upload page). This folder provides the model-specific entry point and handoff;
see `docs/BREED_DIRECTORY_LAYOUT.md`.

Single-photo prediction:

```powershell
python src/model-deploy/breed_identification/__main__.py --help
```

API/UI:

```powershell
uvicorn breed_identification.api:app --host 127.0.0.1 --port 8000
```

The API accepts one JPEG or PNG and returns the Top 3 breed candidates,
uncertainty fields, model version, and model checksum. Softmax scores are not
pedigree probabilities, and staff confirmation is required.
