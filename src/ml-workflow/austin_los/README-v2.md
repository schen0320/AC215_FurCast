# Austin v2 workflow

Historical cloud entry point: `cli.py --legacy-v2`. DAG: Data Collector → Data Processor → Model Training.
Each component owns its Docker shell and entrypoint. Collector, Processor and
Training provide explicit build/push scripts. Workflow only compiles and submits
from a local container; its image does not need to be published.
See the [training handoff](../../../docs/pipeline_handoff.md).
The v2 workflow rebuilds both current and combined datasets and trains one selected model;
it does not implement the handoff's frozen-v1 dual-model quality-gate workflow.

Publish component images from the repository root:

```bash
sh src/data-collector/docker-build-push.sh
sh src/data-processor/austin_los/docker-build-push.sh
sh src/model-training/austin_los/docker-build-push.sh
```

Prepare the source package before submitting the pipeline, and repeat after
training source changes:

```bash
cd src/model-training/austin_los
sh docker-shell.sh
python cli.py --package
exit
```

The v2 training shell builds `Dockerfile.controller`; `Dockerfile.runtime` runs
the uploaded source package on Vertex. The original training `Dockerfile` and
`scripts/build_push.sh` remain available for the existing direct-image workflow.

```bash
# From repository root, after publishing images and training code:
cd src/ml-workflow/austin_los
sh docker-shell.sh
python cli.py --legacy-v2 --pipeline --compile-only
python cli.py --legacy-v2 --pipeline
```

Data images are explicit constants in `data.py`; the runtime image is in `cli.py`.
`model.py` wraps the standalone training `submit.py` as a KFP Python component.
All artifacts use `gs://ac215-furcast/austin/v2/`: `raw.zip` (four current/legacy
source tables), `current/clean.zip`, `combined/clean.zip`,
`code/austin-los-trainer.tar.gz`, and `model/<model>/`. Runs overwrite those outputs;
run serially. Both datasets are built before either is published; the two GCS
uploads are not a single atomic transaction. Training starts only after both succeed.

`--model cox_cs` (default) and `--model km_baseline` select the current dataset.
`--model lgbm` selects combined, using `legacy_min_year: 2020` from its config.
The combined processor retains this run's current validation/test label bytes and
adds legacy only to train, with the May 5, 2025 end-of-day cutoff and a refitted
train-only preprocessor. It does not assert equality to the frozen v1 releases.
No comparison with published v1 is run by the CLI or pipeline.

After upgrading, republish the collector and processor images and re-upload the
training source package. The older raw ZIP contains only two tables and is rejected;
rerun the collector. Standalone `cli.py --train` also selects the default dataset
by model; an explicit `--data-uri` overrides that selection.
Vertex execution IDs and W&B run IDs remain unique. Caching is disabled.

No legacy `gcp/` pipeline or alternate training-only DAG is retained. To train a
published snapshot directly, use the training component's own `cli.py --train --data-uri ...`.

## Known issues

- Exported env vars like `AUSTIN_COLLECTOR_IMAGE` and `AUSTIN_PROCESSOR_IMAGE` are currently not consumed by the workflow code path; image names come from constants in [`data.py`](data.py) (the training runtime image is in [`cli.py`](cli.py)).

## Existing local scientific workflow

`run_product_v1.py` / `run_product_v1.sh` remain available as the original local
EDA/training/evaluation/sample-export workflow. They are independent of KFP.
Package name: `los_cox_workflow`, using the existing Austin uv project and lock.
