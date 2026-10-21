# Breed Identification container handoff

The Breed model component has its own `Dockerfile`, `pyproject.toml`, and
`uv.lock` at `src/model-training/breed_identification/`. The Docker build
context is the repository root so the image can copy the data processor,
training, deployment, workflow, and DVC-restored product checkpoint.

From an authenticated checkout, restore the model and build/run the API:

```powershell
dvc pull -r breed-gcs results/breed_identification/experiments/product_v1.dvc
docker build -f src/model-training/breed_identification/Dockerfile -t furcast-breed .
docker run --rm -p 127.0.0.1:8080:8080 furcast-breed
```

Open `http://127.0.0.1:8080/` for the English upload UI. The API accepts
JPEG/PNG at `POST /predict-breed` and exposes `GET /health`. Training can be
run in the same image by overriding the command and mounting the Oxford image
directory and Torch cache; the exact local workflow is documented in the
model-training README.

This is a Breed-specific container, not the team's final one-command pipeline.
The shared Compose file and integration entry point remain team-level work and
are deliberately not changed here. Historical local container validation is
summarized in `docs/evidence/breed_identification/`.
