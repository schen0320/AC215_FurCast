# LOS-Cox training

Austin competing-risk model training and validation. The import package is
`los_cox`; teammates should use separate sibling service directories/packages.
No Docker configuration is included.

From the repository root:

```bash
uv sync --locked
uv run --locked python -m los_cox.scripts.train_baselines
uv run --locked python -m pytest src/model-training/austin_los/tests
```

- `models/`: lookup, cause-specific Cox and Ridge implementations.
- `scripts/`: training and evaluation entry points.
- `configs/product_v1.yaml`: model-specific configuration.
- `reference/`: committed metric references.
- `tests/`: training, curve and landmark evaluation tests.

Only the ordinary adopted-only Ridge is retained as a research comparator.
It estimates adoption timing among adopted animals, not adoption probability
or remaining time until any exit; current product inference uses CS-Cox only.
The former complete-follow-up Ridge diagnostic is no longer trained or scored.

Source files live directly in this service directory. The build configuration
maps them to the `los_cox` import package; no nested source directory is needed.

Prepared data defaults to `results/austin_los/austin_current_competing/` at the repository
root; fitted models default to `results/austin_los/product_v1/models/`. `FURCAST_ROOT`
overrides data/output roots, not the packaged default configuration.
`--config` accepts an explicit configuration path.

Dependencies flow from data preparation to training to deployment to workflow;
training does not import the deployment package. Historical trusted joblib
artifacts can be loaded with `los_cox.artifacts.load_artifact`; its temporary
legacy module aliases are removed after loading. New training saves namespaced
classes directly.

See the [Austin input/output contract](../../../docs/austin_model_input_output.md).
Model results and limitations are in the
[Austin LOS and P(adopt) report](../../../docs/austin_los_P%28adopt%29_report.md).
