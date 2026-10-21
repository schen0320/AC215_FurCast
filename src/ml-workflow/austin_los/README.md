# LOS-Cox workflow

Import package: `los_cox_workflow`. From the repository root:
Source files live directly here; packaging maps them to `los_cox_workflow`.

```bash
uv sync --locked --project src/model-training/austin_los
uv run --locked --project src/model-training/austin_los python -m los_cox_workflow.run_product_v1
uv run --locked --project src/model-training/austin_los python -m pytest src/ml-workflow/austin_los/tests
```

The workflow runs EDA, support checks, training, validation, landmark evaluation
and the sample export. It starts from prepared Austin data; it does not download
inputs, launch Docker, serve an API or execute the historical tier snapshot step.
Tests live beside the package. All stages use the Austin lock and environment
in `src/model-training/austin_los/`;
local path dependencies connect workflow -> deployment -> training -> data.
Keep the relative service layout when installing.

The shell wrapper uses the interpreter specified by `PYTHON` or the active
environment. For example, after syncing this project:

```bash
PYTHON="$PWD/src/model-training/austin_los/.venv/bin/python" \
  bash src/ml-workflow/austin_los/run_product_v1.sh
```
