# Breed Identification — Milestone 2 checklist

| Milestone 2 item | Breed deliverable | Status |
|---|---|---|
| Reproducible environment | `containers/team/breed-env/pyproject.toml`, `uv.lock`; module-level `pyproject.toml`, `uv.lock` | Complete |
| Docker image and build instructions | `containers/team/breed.Dockerfile`, `docs/BREED_CONTAINERS.md` | Complete; rebuilt and verified locally |
| One-command container pipeline | `scripts/run_breed_containers.sh` / `make breed-run` | Container test/audit/evaluation command is complete; raw-archive preprocessing is a separate command, so the full raw-to-result flow is not yet one command |
| Data ingestion/preprocessing | verified archive service, frozen split, full hash/decode audit, 300×300 train/eval transforms | Containerized preprocessing is available separately; full audit evidence is saved |
| Baseline and adapted model | EfficientNet-B0 baseline plus ImageNet-pretrained EfficientNet-B3 transfer-learning model | Models and metrics are documented; the Breed container validation uses the saved B3 model rather than training it |
| Model versions and hyperparameters | artifact configs, history, class map, SHA-256 provenance | Complete |
| Held-out evaluation | 3,669-image test run with Top-1, Top-3, Macro F1, classification report and confusion matrix | Complete |
| Early experiments and next decision | B0/B3 comparison, error analysis, limitations and external-data result | Complete |
| Sample input to output | external per-image predictions and upload API JSON examples | Complete |
| Working app skeleton | English upload UI + FastAPI `/predict-breed` and `/health` | Complete |
| Data/version tracking | four Breed-specific DVC pointers for raw archive, preprocessed images, frozen split and B3 model | Initial push completed to `gs://ac215-furcast/breed-identification` (7,338 objects); a later local status check was blocked by a DVC database-open error |
| Running environment evidence | `docs/figures/breed_ui_running.png`, `docs/figures/breed_container_running.txt` | Complete |

The Breed component has a locked CPU container environment, a working FastAPI-backed
upload page, saved model/evaluation evidence, and a low-confidence/ambiguous prediction
policy that reports `possibly mixed / not sure`. The raw-archive preprocessing command is
separate from the one-command Docker evaluation runner; model training itself was not part
of that Docker validation run. Keep these distinctions clear in the presentation.

Project-level items still owned by the whole team are final combined Compose evidence,
slides, and the final `milestone2` branch/commit submitted on Canvas. RAG is not required
for this vision component. Breed-specific DVC objects were already pushed to the team
bucket; confirm access and billing arrangements with the project owner before using other
cloud resources.

The component's current measured results are in
`breed_identification/reports/milestone2_validation_20261021/VALIDATION.md`.
