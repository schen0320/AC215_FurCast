# LOS-Cox data preparation

## Approved combined data release

The current handoff is [combined_competing/v1](../../../docs/austin_combined_competing_v1.md):
166,910 train / 5,755 validation / 3,440 test rows, 90 ordered features, paired
preprocessor and a separate DVC provenance target. Muxin approved the May 5 local
end-of-day legacy cutoff and retention of original current data. Cross-system
physical-animal linkage remains a limitation. Follow the linked release receipts
and use the latest training `--data-uri` entry point; the earlier B-only and
identity-gated routes below are retained for their historical data versions.

## MS3 legacy schema handoff — PR #11

Start with [the legacy/current schema boundary, exact pull/read commands and
field mapping](../../../docs/austin_ms3_preprocessing.md). The recommended target
is `results/austin_los/austin_legacy_schema_v1.dvc`: independent B-layer legacy
features and observed competing-risk labels, with all episodes `unassigned`.
It has not been concatenated with current or added to train. Unknown primary
breed/color equivalence remains explicit missing data with original descriptors
in DVC provenance. Readability does not establish matrix/model compatibility.
Keep using the team-designated branch and existing PR; see the root `AGENTS.md`.
Muxin can continue training development on the original current C bundle. See
[the training input/switch contract](../../../docs/austin_training_data_switch.md):
the independent legacy B tables cannot enter the existing C loader by changing
only a path. This PR does not modify her training or enable new training flags.
The [clean B-to-C exporter and concrete ID investigation](../../../docs/austin_clean_to_training_bundle.md)
reuse the published tables. Until identity evidence is supplied, its real-data
preflight leaves legacy unassigned and stops before fitting or creating a C bundle.

### Muxin's legacy/current merge contract

The newer [merge-contract preflight and decision summary](../../../docs/austin_contract_merge_preflight.md)
implements the May 5 legacy observation cutoff, nearest eligible outcome pairing,
frozen current evaluation checks, combined train-only preprocessing, and explicit
`combined_competing` publisher path. Cross-system IDs are recorded as
unidentifiable under the known limitation, not used as a gate. The real-data run
is a local preview only: it exposed unresolved migration-record handling and a
90-column schema, so it has not created or published a DVC release.

## Existing pipeline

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
and pipeline guards. Raw data is not included; Docker files for the v2 cloud component are provided.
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

## Current v2 cloud component

Run `sh docker-shell.sh`, then `python cli.py --clean`. The collector must first
produce a raw ZIP with all four current/legacy tables. The processor builds both
`current/clean.zip` and `combined/clean.zip` under `gs://ac215-furcast/austin/v2/`.
Override destinations with `--current-uri` and `--combined-uri`; `--output-uri`
remains an alias for the current destination. The old two-table raw ZIP is rejected.

`build_combined.py` reuses the legacy candidate, EOD censoring and retain-current
rules. Legacy enters train only. Combined validation/test label bytes and row
order are copied from this run's current bundle; preprocessing is fitted on the
combined training rows only. This working v2 build does not claim equality to
published v1 data, and performs no reference-v1 comparison.

The pipeline routes Cox/KM to current and LGBM to combined. Both ZIPs are built
before upload; uploads replace separate GCS objects, so run serially and proceed
to training only when processing succeeds. Publish updated component images with
`sh docker-build-push.sh`. See the [workflow instructions](../../ml-workflow/austin_los/README.md).
