# LOS-Cox data preparation

Import package: `los_cox_data`. Uses the shared Austin lock and environment
in `src/model-training/austin_los/`. From the repository root:

```bash
uv sync --locked --project src/model-training/austin_los
uv run --locked --project src/model-training/austin_los python -m los_cox_data.furcast_data austin --help
uv run --locked --project src/model-training/austin_los python -m los_cox_data.export_competing_arrays --help
uv run --locked --project src/model-training/austin_los python -m pytest src/data-processor/austin_los/tests
```

This directory owns Austin label building, train-only feature fitting, sparse
matrix export and data-pipeline orchestration. `tests/` contains the Austin data
and pipeline guards. No raw data or Docker configuration is included.
`FURCAST_ROOT` selects the project root. Austin input defaults to
`raw/austin_los/raw_austin/` under that root; `--data-root` overrides the input directory.
Outputs default to `results/austin_los/`. To rebuild without overwriting frozen outputs:

```bash
uv run --locked --project src/model-training/austin_los python -m los_cox_data.run_data_pipeline --out results_rebuild
```

## Frozen data and models (DVC)

The repository tracks four Austin snapshots with DVC:

- `raw/austin_los/raw_austin.dvc`: all four downloaded Austin JSON files (current and legacy).
- `results/austin_los/austin_current_competing.dvc`: train/validation/test matrices and
  labels, shared episode split assignments, intake features, feature names,
  audit metadata and the train-fitted preprocessor.
- `results/austin_los/product_v1.dvc`: current experiment outputs, including
  CS-Cox, lookup and one adopted-only Ridge research comparator under `models/`.
- `results/austin_los/baseline_v1.dvc`: historical experiment outputs.

For comparable Austin experiments, use the same Git revision of these pointers
and preserve its episode split assignments, especially the held-out test set.
Models may use different features, but must not independently resplit episodes
or refit preprocessing on validation/test. This freezes Austin splits only;
other datasets/models do not automatically share this test population.

From the repository root, check local snapshots with
`uv run --locked --project src/model-training/austin_los dvc status`.
After an intentional data/model update, run:

```bash
uv run --locked --project src/model-training/austin_los dvc add \
  raw/austin_los/raw_austin results/austin_los/austin_current_competing \
  results/austin_los/product_v1 results/austin_los/baseline_v1
git add raw/austin_los/.gitignore raw/austin_los/raw_austin.dvc results/austin_los/.gitignore \
  results/austin_los/austin_current_competing.dvc \
  results/austin_los/product_v1.dvc results/austin_los/baseline_v1.dvc
```

Commit pointers together with the corresponding code/config revision. Data
contents stay outside Git. `dvc add` caches locally but does not upload.
The publisher must `dvc push` to the configured authorized remote; teammates
can then check out the matching Git revision and `dvc pull` instead of
regenerating splits. A successful local status check does not verify upload.

Source files live directly here; packaging maps them to `los_cox_data`.

The inherited general data CLI still contains optional non-Austin branches;
their missing external components are not supplied or validated by this service.


## GCP v2 component

`sh docker-shell.sh` builds this component locally and opens Bash. Run
`python cli.py --clean` to transform `v2/raw.zip` into `v2/clean.zip`.
`sh docker-build-push.sh` explicitly publishes `austin-processor:v2`.
See [the v2 guide](../../../docs/AUSTIN_GCP_PIPELINE_ZH.md).

The scientific modules/configs/tests were synchronized from
`milestone3-runcloud` at `45d6df1`. They include combined-data release machinery;
the simple cloud CLI still rebuilds current data and does not claim to recreate
the approved frozen combined release. See `configs/combined_release_v1.json`.
