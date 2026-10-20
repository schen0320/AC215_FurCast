# LOS-Cox workflow

Import package: `los_cox_workflow`. From the repository root:
Source files live directly here; packaging maps them to `los_cox_workflow`.

```bash
uv sync --locked
uv run --locked python -m los_cox_workflow.run_product_v1
uv run --locked python -m pytest src/ml-workflow/austin_los/tests
```

The workflow runs EDA, support checks, training, validation, landmark evaluation
and the sample export. It starts from prepared Austin data; it does not download
inputs, launch Docker, serve an API or execute the historical tier snapshot step.
Tests live beside the package. Shared dependencies are resolved in the root
workspace lock; teammate workflows can occupy other sibling service folders.
