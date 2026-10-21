# LOS-Cox prediction

Import package: `los_cox_deploy`. This is batch prediction, not an HTTP service.
It loads the fitted model from the training package and does not retrain.
Source files live directly here; packaging maps them to `los_cox_deploy`.

Uses the shared Austin lock and environment in `src/model-training/austin_los/`.
The local manifest packages source; it does not define a separate locked environment.
From the repository root:

```bash
uv sync --locked --project src/model-training/austin_los
uv run --locked --project src/model-training/austin_los python -m los_cox_deploy.scripts.predict_sample \
  --days-in-shelter 14 --sample-size 5
uv run --locked --project src/model-training/austin_los python -m pytest src/model-deploy/austin_los/tests
```

- `prediction_schema.py`: validated request/response models.
- `product_outputs.py`: public response conversion.
- `scripts/predict_sample.py`: label-free `predict_animals` and sample CLI.
- `tests/`: inference and output contract regressions.

The response exposes only conditional next-30-day adoption probability and
median remaining time until any exit, plus identifiers/window metadata.
No tier or other/still probability is exposed. JSON, CSV and generated JSON
Schemas default to `results/austin_los/product_v1/sample_predictions.*`.

No Docker configuration is included. See the
[Austin input/output contract](../../../docs/austin_model_input_output.md).
