# Breed Identification — Milestone 2 checklist

| Milestone 2 item | Breed deliverable | Status |
|---|---|---|
| Reproducible environment | `containers/team/breed-env/pyproject.toml`, `uv.lock`; module-level `pyproject.toml`, `uv.lock` | Complete |
| Docker image and build instructions | `containers/team/breed.Dockerfile`, `docs/BREED_CONTAINERS.md` | Complete; updated image awaits Docker/GCP execution |
| One-command container pipeline | `scripts/run_breed_containers.sh` / `make breed-run` | Complete |
| Data ingestion/preprocessing | verified archive service, frozen split, full hash/decode audit, 300×300 train/eval transforms | Complete |
| Baseline and adapted model | EfficientNet-B0 baseline plus ImageNet-pretrained EfficientNet-B3 transfer-learning model | Complete |
| Model versions and hyperparameters | artifact configs, history, class map, SHA-256 provenance | Complete |
| Held-out evaluation | 3,669-image test run with Top-1, Top-3, Macro F1, classification report and confusion matrix | Complete |
| Early experiments and next decision | B0/B3 comparison, error analysis, limitations and external-data result | Complete |
| Sample input to output | external per-image predictions and upload API JSON examples | Complete |
| Working app skeleton | English upload UI + FastAPI `/predict-breed` and `/health` | Complete |
| Data/version tracking | dataset version JSON, manifest/model hashes, pinned Git commit; team DVC/GCS layer | Complete for component |

Project-level items still owned by the whole team are the VM/running-instance screenshot,
successful execution of the newly updated container on Docker/GCP, final combined Compose
evidence, slides, and the final `milestone2` branch/commit submitted on Canvas. RAG is not
required for this vision component.

The component's current measured results are in
`breed_identification/reports/milestone2_validation_20261021/VALIDATION.md`.
