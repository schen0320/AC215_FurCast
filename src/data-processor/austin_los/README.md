# LOS-Cox data preparation

Import package: `los_cox_data`. From the repository root after `uv sync --locked`:

```bash
uv run --locked python -m los_cox_data.furcast_data austin --help
uv run --locked python -m los_cox_data.export_competing_arrays --help
uv run --locked python -m pytest src/data-processor/austin_los/tests
```

This directory owns Austin label building, train-only feature fitting, sparse
matrix export and data-pipeline orchestration. `tests/` contains the Austin data
and pipeline guards. No raw data or Docker configuration is included.
`FURCAST_ROOT` selects the root containing `raw/` and `results/`.

Source files live directly here; packaging maps them to `los_cox_data`.

The inherited general data CLI still contains optional non-Austin branches;
their missing external components are not supplied or validated by this service.
