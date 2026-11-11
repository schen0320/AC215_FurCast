# Austin v2 workflow

Active cloud entry point: `cli.py`. DAG: Data Collector → Data Processor → Model Training.
Each component owns its Docker shell and entrypoint. Collector, Processor and
Training provide explicit build/push scripts. Workflow only compiles and submits
from a local container; its image does not need to be published.
See the [training handoff](../../../docs/pipeline_handoff.md).
The current v2 workflow rebuilds current data and trains one selected model;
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
python cli.py --pipeline --compile-only
python cli.py --pipeline
```

Data images are explicit constants in `data.py`; the runtime image is in `cli.py`.
`model.py` wraps the standalone training `submit.py` as a KFP Python component.
All artifacts use `gs://ac215-furcast/austin/v2/`: raw.zip, clean.zip,
code/austin-los-trainer.tar.gz, model/. Runs overwrite those outputs; run serially.
Vertex execution IDs and W&B run IDs remain unique. Caching is disabled.

No legacy `gcp/` pipeline or alternate training-only DAG is retained. To train a
published snapshot directly, use the training component's own `cli.py --train --data-uri ...`.

## Existing local scientific workflow

`run_product_v1.py` / `run_product_v1.sh` remain available as the original local
EDA/training/evaluation/sample-export workflow. They are independent of KFP.
Package name: `los_cox_workflow`, using the existing Austin uv project and lock.
