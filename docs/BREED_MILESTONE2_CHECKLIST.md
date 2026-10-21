# Breed Identification — Milestone 2 deliverables

| Requirement | Breed evidence | Status |
|---|---|---|
| Reproducible environment | `src/model-training/breed_identification/pyproject.toml` and `uv.lock` | Included |
| Containerized component | `src/model-training/breed_identification/Dockerfile` | Included; builds from repository root after DVC pull |
| Data ingestion/preprocessing | `src/data-processor/breed_identification/`, frozen split manifest and prepared images via DVC | Included |
| Baseline and adapted model | EfficientNet-B0 baseline evidence and selected ImageNet-pretrained EfficientNet-B3 | Included |
| Evaluation | Oxford held-out test metrics, classification report, confusion matrix, error examples | Included |
| External data check | 95 outside photos, 86 scored, per-image results and limitations | Included |
| Working app skeleton | English upload UI and FastAPI `/predict-breed`, `/health` endpoints | Included |
| Data/version tracking | DVC pointers and `breed-gcs` remote | Included; remote URL is `gs://ac215-furcast/breed-identification` |
| Running environment evidence | UI screenshot and saved local container-validation evidence | Included |
| Team one-command pipeline | Shared Compose/orchestration and final team integration | Remains team-level work |

Results and limitations are summarized in `breed_identification_model_report.md`.
The classifier is closed-set and cannot reliably determine mixed-breed ancestry;
low-confidence or ambiguous predictions are flagged for staff review.
