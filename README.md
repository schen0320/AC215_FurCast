# FurCast — AC215 Group 17

Research prototype for shelter staff: breed identification, slow-adoption risk,
Austin shelter outcomes/LOS, and photo engagement assessment. These models have
different targets and populations; their labels are never pooled.

## MS2 entry points

Use the `milestone2` branch. Code, locks, reports and DVC pointers live in Git;
datasets and model weights live outside Git. See the [verified status and remaining
submission steps](docs/ms2_status_2026-10-21.md).

| Component | Maintained location | Output |
|---|---|---|
| Austin | `src/*/austin_los/` | Shelter outcome probabilities and LOS estimates |
| Adoption | `src/model-training/adoption_prediction/` | Risk of AdoptionSpeed category 3 or 4 |
| Breed | `src/*/breed_identification/` | Breed estimates with uncertainty limitations |
| Pawpularity | `src/*/pawpularity/` | Photo/profile engagement score, 1–100 |
| Photo demo | `src/api-service/`, `src/frontend-app/` | A page calling real image inference |

## Restore data

Install Git, Python 3.12, uv, Docker with Compose, and DVC with GCS support.
Use your own authorized Google account for Application Default Credentials.
The bucket being visible in the console does not by itself configure local DVC.

```bash
uv tool install 'dvc[gs]'
gcloud auth application-default login
dvc pull raw/pawpularity.zip.dvc results/pawpularity/reference.dvc
```

The two inputs must first have been pushed by their owner. If DVC reports missing
objects, use the [delivery instructions](docs/ms2_delivery.md); do not create empty
data directories or treat a pointer as an uploaded file. Never commit credentials.

## One-command container pipeline

After restoring the inputs:

```bash
bash scripts/run_ms2.sh
```

This builds separately locked preprocessing, training and API images, rebuilds the
photo dataset from the original archive, trains the frozen-encoder baseline, then
serves the page at <http://localhost:8080>. Each run uses a new `outputs/ms2/` folder.
The encoder weights are downloaded during image build; preparation and training
run without network access. Allow several GB of RAM/disk and time for CPU training.

Adoption uses the prepared package in `results/petfinder_adoption/preprocessing/`:

```bash
dvc pull results/petfinder_adoption/preprocessing.dvc results/petfinder_adoption/experiments/baseline_v1.dvc
make adoption-workflow RUN=baseline_v2
make adoption-predict RUN=baseline_v2
```

Choose an unused run name. The workflow runs training, validation diagnostics and frozen-model test in Docker; it does not run collection or preprocessing. `make adoption-train` and `make adoption-evaluate-test` run the stages separately. The `adoption` remote points to `gs://ac215-furcast/petfinder-adoption`.

See the [Adoption runbook](docs/adoption_prediction_runbook_en.md), [file reference](docs/adoption_prediction_files_en.md), and [integration history](docs/adoption_prediction_history_en.md). The team Compose profile remains available for training with shared host directories.

The optional `breed` profile serves the existing Breed API on port 8081 after its
model is restored to `results/breed_identification/experiments/product_v1/`.
Austin retains its [existing workflow](src/ml-workflow/austin_los/README.md).

## Fast native demo using the saved baseline

```bash
dvc pull results/pawpularity/experiments/baseline_v1.dvc
uv run --locked --project src/api-service python src/api-service/server.py
```

The native API and real-model inference were verified. Docker build checks and
end-to-end container execution are tracked separately; a native test does not
prove Docker execution. See [Pawpularity metrics and limitations](docs/pawpularity_handoff.md)
and [Adoption commands](src/model-training/adoption_prediction/README.md).

## Data/model ownership

Use one repository-wide DVC configuration with module-specific remote paths.
Each module owner adds their actual raw/prepared/split/model files and pushes them;
commit only the pointers and code. Avoid overlapping parent/child DVC ownership.
Do not overwrite another member's `.dvc` pointer or local authentication settings.

The photo demo uses Pawpularity only. Selection of the eventual dashboard's risk
model remains a team decision. Malaysia PetFinder performance does not establish
US shelter performance; engagement does not establish adoption effects.
