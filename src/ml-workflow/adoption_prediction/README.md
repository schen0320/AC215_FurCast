# Adoption workflow

This component orchestrates existing training and evaluation scripts using the prepared data in `results/petfinder_adoption/preprocessing/`. It does not collect data or fit preprocessing.

- `run.sh`: compatibility wrapper that dispatches to Docker Make targets (`RUN=name` arguments).
- `run.py`: call training/validation, then frozen-model test. Stop if training fails. Test and plots are enabled by default.
- `run_container.py`: build and manage Docker containers, copy repository inputs and export artifacts. Supports `train`, `evaluate-test`, `workflow`, and `predict` stages.

```bash
# From the repository root; use an unused experiment name.
make adoption-workflow RUN=baseline_v2
make adoption-predict RUN=baseline_v2
```

All model code executes inside Docker. The host launcher requires only Python's standard library, Docker with Compose, and Make. The workflow container calls `train.py` followed by `evaluate_test.py`; the training script does not call test itself.

Training and test produce 12 core files, including the default validation plot. The Docker workflow adds `container_execution.json` with the image ID and workflow source hash. Outputs go to `results/petfinder_adoption/experiments/<run>/`.

`make adoption-train` and `make adoption-evaluate-test` run the stages separately. Commands ending in `-local` are optional host debugging tools.

Vertex AI Pipelines is not implemented. GCS is configured as DVC artifact storage, not as a training runtime. Data transfer to GCS is a separate DVC operation.

Runbook: [Docker commands](../../../docs/adoption_prediction_runbook_en.md)

File reference: [Inputs and outputs](../../../docs/adoption_prediction_files_en.md)
