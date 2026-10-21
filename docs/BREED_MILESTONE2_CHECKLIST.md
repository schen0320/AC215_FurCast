# Breed Identification — Milestone 2 checklist

| Milestone 2 item | Breed deliverable | Status |
|---|---|---|
| Reproducible environment | `containers/team/breed-env/pyproject.toml`, `uv.lock`; module-level `pyproject.toml`, `uv.lock` | Complete |
| Docker image and build instructions | `containers/team/breed.Dockerfile`, `docs/BREED_CONTAINERS.md` | Complete; rebuilt and verified locally |
| One-command container pipeline | `scripts/run_breed_containers.sh` / `make breed-run` | Complete |
| Data ingestion/preprocessing | verified archive service, frozen split, full hash/decode audit, 300×300 train/eval transforms | Complete |
| Baseline and adapted model | EfficientNet-B0 baseline plus ImageNet-pretrained EfficientNet-B3 transfer-learning model | Complete |
| Model versions and hyperparameters | artifact configs, history, class map, SHA-256 provenance | Complete |
| Held-out evaluation | 3,669-image test run with Top-1, Top-3, Macro F1, classification report and confusion matrix | Complete |
| Early experiments and next decision | B0/B3 comparison, error analysis, limitations and external-data result | Complete |
| Sample input to output | external per-image predictions and upload API JSON examples | Complete |
| Working app skeleton | English upload UI + FastAPI `/predict-breed` and `/health` | Complete |
| Data/version tracking | four Breed-specific DVC pointers for raw archive, preprocessed images, frozen split and B3 model | Local DVC complete; GCS push awaits the approved GCP project |
| Running environment evidence | `docs/figures/breed_ui_running.png`, `docs/figures/breed_container_running.txt` | Complete |

The teacher's priority items are covered for this component: the data/model workflow is
containerized with a locked per-container `pyproject.toml` and `uv.lock`; the FastAPI-backed
upload page is working; and local running-environment evidence is saved. The uncertainty
policy also reports `possibly mixed / not sure` for low-confidence or ambiguous output.

Project-level items still owned by the whole team are final combined Compose evidence,
slides, and the final `milestone2` branch/commit submitted on Canvas. RAG is not required
for this vision component. A team-approved, billing-enabled GCP project is still required
before the Breed DVC cache can be pushed to GCS.

The component's current measured results are in
`breed_identification/reports/milestone2_validation_20261021/VALIDATION.md`.
