# Austin ML workflow

The workflow orchestrates existing Austin tasks. It does not contain a second implementation of preprocessing or model fitting.

## Task ownership

| Stage | Implementation | Output |
|---|---|---|
| Collect | `src/data-collector/austin_los/ms5_task.py` | Four source tables, collection metadata and checksums |
| Preprocess | `src/data-processor/austin_los/ms5_data.py`, `build_combined.py` | Current and combined feature bundles, labels, split audit |
| Train | `src/model-training/austin_los/retrain.py` | Cox and LightGBM fitted from scratch, preprocessors and fit membership |
| Evaluate | `src/model-training/austin_los/promotion.py`, `src/model-deploy/austin_los/release.py` | Metrics, gate decision, optional paired bootstrap |
| Archive | `src/model-deploy/austin_los/storage.py` | Immutable archive manifest and optional verified GCS upload |
| Orchestrate | `run_ms5.py`, `pipeline_ms5.py`, `cli.py` | Run identity, fingerprints, state and task dependencies |
| Deploy | `src/model-deploy/austin_los/gke_release.py`, `scripts/gke/rollout.py` | Guarded model rollout, readiness checks and restoration on failure |

## Application releases and model training

`.github/workflows/m5-deploy.yml` runs on main pushes. It runs M5 CI, builds application images, publishes them and updates the GKE application when deployment is enabled. An application release is not model retraining.

`.github/workflows/austin-ml.yml` collects Austin data, detects meaningful changes, trains the two models, evaluates them and saves artifacts. Main defaults to real historical-replay training on relevant pushes and scheduled checks. Manual runs default to the same purpose; strict promotion is an explicit option. Training executes on a GitHub-hosted Ubuntu runner. Its separate deploy job requires an eligible real promotion result, deployment configuration and cloud authentication.

Both workflows serialize deployment through the same concurrency group. Existing application WIF providers trust `m5-deploy.yml`; they do not automatically authorize `austin-ml.yml`.

## Evaluation purposes

`--mode real` uses actual source data. `--mode simulated` uses generated fixtures and cannot authorize deployment.

`--evaluation-purpose historical-replay` uses an already observable historical month. Historical final-test animals are excluded from fitting but may appear in historical evaluation. Train, validation and evaluation animals remain disjoint. Results are historical checks, not new independent evidence. This purpose always prohibits deployment, even when numerical metrics improve.

`--evaluation-purpose promotion` requires independent evaluation data and a verified incumbent. Historical final-test animals are excluded from every split. A fixed evaluation batch is consumed before scoring and cannot be reused to select another candidate. In ephemeral CI, real promotion also requires durable GCS state.

Deleting reports does not change whether animals were previously used. The historical membership file and batch-consumption records are part of the isolation controls.

## Temporal splits and support

The latest complete intake month with 90 days of observation is selected from the source snapshot date. This is recalculated on later runs; it is not a permanently fixed evaluation month.

For an August 2026 evaluation batch:

| Split | Intake interval, start inclusive and end exclusive | Outcome cutoff |
|---|---|---|
| Train | Before April 3, 2026 | April 3, 2026 |
| Validation | April 3 to August 1, 2026 | August 1, 2026 |
| Evaluation | August 1 to September 1, 2026 | November 30, 2026 |

Membership follows intake dates. Outcome cutoffs determine which events can contribute labels; later outcomes are not used as known events. Feature transforms and the duration outlier threshold are fitted on training data only.

Promotion additionally requires the intake month to begin after `promotion_not_before`, currently October 12, 2026. The first complete eligible month is November 2026, observed through March 1, 2027. Historical replay does not apply this independence boundary but still rejects future observation cutoffs.

Support checks require enough rows, adoption and other-exit events, landmark support and follow-up. These are operational checks, not a formal statistical power calculation. The support audit reports rows before filtering, historical membership overlap, rows after filtering, rows after animal isolation and event counts. Lowering a date boundary alone does not establish independence or adequate support.

Known limitations include present-day database snapshots rather than historical ingestion-time snapshots, inherited unmatched-intake censoring heuristics, and incomplete cross-source animal identity mapping.

## Validation gate

| Check | Requirement |
|---|---|
| Cox C-index at d0 and d30 | Above 0.5 and no regression against the same-batch incumbent |
| Cox median calibration | Distance from 0.5 must not increase |
| LightGBM Brier at d0 and d30 | Must not increase |
| LightGBM BSS | Above zero |
| LightGBM calibration | Absolute calibration-in-the-large error must not increase |
| Improvement | At least one primary metric improves |
| Paired uncertainty | With a comparison model, the d0 Brier improvement interval must have a positive lower bound |
| Integrity | Valid artifacts, predictions, provenance and animal isolation |

The bootstrap uses 200 animal-level paired resamples. Missing incumbents, invalid metrics, insufficient support and historical replay cannot authorize promotion. Candidate metrics can still be generated without an incumbent; they do not demonstrate improvement over the deployed model.

## Local operation

From the repository root:

```bash
uv sync --locked --project src/model-training/austin_los --python 3.12
uv run --locked --project src/model-training/austin_los python \
  src/ml-workflow/austin_los/run_ms5.py \
  --mode real --evaluation-purpose historical-replay
```

Repeat unchanged inputs to check `skipped_no_meaningful_change`. Use `--force` to repeat a replay intentionally. It does not bypass promotion checks. `--raw-dir` reuses a checksum-verified four-table snapshot. `--incumbent` supplies a compatible release manifest for same-batch comparison; it is optional for replay training.

```bash
uv run --locked --project src/model-training/austin_los python \
  src/ml-workflow/austin_los/run_ms5.py \
  --mode real --evaluation-purpose promotion --require-durable-state \
  --gcs-prefix gs://ac215-furcast/austin/ms5 --incumbent /path/to/release.json
```

This second command may block before training when promotion data are unavailable. Run replay explicitly to train and inspect a candidate without claiming promotion eligibility.

## Storage and reproducibility

Local output: `outputs/austin-ms5/<namespace>/runs/<run_id>/`, where the namespace distinguishes real, simulated and historical-replay runs.

- `raw/`: source tables and collection metadata.
- `current/`, `combined/`: processed features, labels, matrices and split audits.
- `candidate/`: both model packages and fit provenance.
- `code/`: source snapshot, configuration, dependency and environment information.
- `run.json`, `metrics.json`, `gate.json`: run status, evaluation and deployment decision.
- `release.json`, `archive-manifest.json`: model identity and file checksums.
- `completed.json`: successful processing fingerprint; not a deployed-model pointer.

With `--gcs-prefix`, the complete version is published to `<prefix>/<namespace>/runs/<run_id>/`. Uploads use create-only semantics and read-back checksum verification. Without GCS, a runner's raw and processed files disappear when its job ends. GitHub artifacts retain reports and candidate packages for 14 days and compact state for 90 days; they are not a permanent complete dataset archive.

Source content, code, configuration, incumbent identity and evaluation month affect retraining. Retrieval timestamps alone do not. State restoration is limited to the same branch and namespace, so test-branch artifacts cannot suppress main training.

## GitHub Actions operation

Open Actions, select **Austin ML workflow**, then **Run workflow**. Select **main**, `mode=real` and `evaluation_purpose=historical-replay` for real candidate training. Use `force=true` for an intentional full run, then `force=false` with unchanged inputs to verify skipping.

For strict promotion, select `evaluation_purpose=promotion`. An expected `blocked` or `rejected` decision completes the check with `eligible=false`; the Summary displays the reason and the deployment job is skipped. Crashes, unexpected exit codes and inconsistent eligibility reports fail the check. A green workflow does not mean a model was deployed.

Inspect the Summary and download `austin-ms5-<run_id>` from Artifacts. Check `simulated=false`, `evaluation_purpose`, `status`, `git_sha`, metrics and gate reasons. Confirm the run belongs to main and the intended commit. Workflow configuration alone is not evidence that a scheduled trigger or model deployment actually ran.

Optional cloud variables: `AUSTIN_MS5_GCS_PREFIX`, `AUSTIN_MS5_WIF_PROVIDER`, `AUSTIN_MS5_SERVICE_ACCOUNT`, `AUSTIN_MS5_INCUMBENT_URI`. Model deployment also requires `ENABLE_AUSTIN_GKE_DEPLOY`, `GKE_ML_WIF_PROVIDER` and `GKE_DEPLOY_SERVICE_ACCOUNT` with appropriately scoped identity trust and permissions.

## Vertex execution

KFP runs `collect -> preprocess -> train -> validate -> archive`. Each component invokes its task module. The DAG archives results; it does not deploy to GKE.

```bash
uv run --locked --project src/model-training/austin_los --group ci python \
  src/ml-workflow/austin_los/cli.py --pipeline --compile-only \
  --output outputs/austin-ms5/pipeline.yaml
```

For a paid cloud run, publish the task image and supply its immutable digest:

```bash
uv run --locked --project src/model-training/austin_los --group ci python \
  src/ml-workflow/austin_los/cli.py --pipeline \
  --project ac215-508611 --region us-central1 \
  --service-account furcast-ml@ac215-508611.iam.gserviceaccount.com \
  --image REGISTRY/IMAGE@sha256:DIGEST \
  --gcs-prefix gs://ac215-furcast/austin/ms5 \
  --mode real --evaluation-purpose historical-replay \
  --training-cpu 2 --training-memory 8Gi
```

The command waits for completion unless `--async` is supplied. An async submission receipt is not proof of successful execution. Larger training memory can address capacity limits. Current algorithm threads remain capped at two; extra CPU does not guarantee acceleration. GPU training is not configured.

Moving Actions training to Vertex additionally requires exact workflow/branch WIF trust, job-submission and service-account impersonation permissions, a runtime account with data/image access, image publishing, submission and waiting, retrieval of terminal reports, and durable state integration. Keep the deployment gate after the cloud job; submission success alone must never authorize deployment.

## Tests

```bash
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 bash scripts/ci/austin-model.sh
```

Tests cover data isolation, support diagnostics, temporal labels, fingerprinting, batch reservation, validation decisions, artifact integrity and archive failures. Live training and deployment evidence must be verified separately in main workflow runs.

## Main execution evidence

The [main evidence index](../../../docs/evidence/ms5/austin/README.md) records real
training, unchanged-input skipping and application rollout at commit `9e38bd6`.
The replay produced both candidates without an incumbent comparison; it did not
promote a new model. Candidate/report artifacts expire after 14 days, compact state
after 90 days. That main run did not enable complete GCS dataset archiving.
