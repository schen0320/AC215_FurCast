# Breed Identification - Milestone 2 Checklist

| Milestone 2 item | Breed deliverable | Status |
|---|---|---|
| Reproducible environment | `containers/team/breed-env/pyproject.toml`, `uv.lock`; module-level `pyproject.toml`, `uv.lock` | Ready |
| Breed container definition | `containers/team/breed.Dockerfile` | Ready for team integration |
| One-command container pipeline | Shared Compose/runner integration | Pending team-level integration; these shared files are intentionally outside this Breed-only contribution |
| Data ingestion and preprocessing | Verified Oxford archive, frozen split manifest, data audit, transforms | Breed scripts and DVC pointers are provided; connect them to the shared team runner |
| Baseline and adapted model | Corrected EfficientNet-B0 baseline and ImageNet-pretrained EfficientNet-B3 | Metrics and history are documented; the saved B3 checkpoint is the product model |
| Model versions and hyperparameters | Checkpoint config, class map, history, SHA-256 provenance | Ready |
| Held-out evaluation | 3,669-image Oxford test evaluation: Top-1, Top-3, Macro F1, report, and confusion matrix | Results available |
| Early experiments and next decision | B0/B3 comparison, error analysis, limitations, and external-photo evaluation | Results available |
| Sample input to output | External per-image predictions and upload API JSON examples | Available |
| Working app skeleton | English upload UI with FastAPI `/predict-breed` and `/health` endpoints | Available |
| Data/version tracking | Breed pointers for source archive, prepared images, frozen splits, and B3 model | DVC pointers and Breed GCS remote are configured; the prior push reported 7,338 objects |
| Running-environment evidence | `docs/figures/breed_ui_running.png` and `docs/evidence/breed_identification/breed_container_running.txt` | Available |

The Breed contribution includes a locked CPU container environment, the
breed-specific Dockerfile, a FastAPI-backed upload page, saved model/evaluation
evidence, and a low-confidence/ambiguous prediction policy that asks staff to
review uncertain results. The component's one-command Python pipeline is
documented in `breed_identification/README.md`; connection to the shared
team-level Compose runner remains integration work. Model training itself was
not performed by the previous container validation run.

Project-level items owned by the whole team are the final combined Compose
workflow/evidence, presentation slides, and final submission commit. RAG is
not required for this vision component.
