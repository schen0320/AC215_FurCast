# Breed Identification deployment

Inference and FastAPI/UI deployment for the validation-selected B3 model.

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
