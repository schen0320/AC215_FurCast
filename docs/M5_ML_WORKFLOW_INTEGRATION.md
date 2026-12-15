# M5 Austin ML workflow

The current workflow on `main` trains Austin candidates from real data using historical replay by default. Strict promotion is a separate evaluation purpose. Training a candidate, approving a model, and deploying an application are distinct operations.

## Implementation and verified scope

| Requirement | Implementation | Verified scope |
|---|---|---|
| Integrated preprocessing, training and evaluation | `run_ms5.py` orchestrates the collector, processor, trainer and release evaluator; `pipeline_ms5.py` provides the five-stage KFP DAG | Real-data training and evaluation completed on main |
| Retraining on data or code changes | `austin-ml.yml` handles relevant pushes, scheduled collection and manual runs; input/code/configuration fingerprints decide whether to retrain | A main push triggered real training; a repeated real run skipped unchanged effective inputs |
| Performance validation before deployment | `promotion.py` checks metrics; `release.py` checks artifacts, serving compatibility, provenance and evaluation purpose | Historical replay is ineligible for deployment; no successful real candidate promotion is claimed |
| Application delivery | `m5-deploy.yml` runs CI, builds digest-pinned application images and rolls out GKE resources | Main application delivery and health checks succeeded using existing model artifacts |

Successful application delivery does not prove that a newly trained model was promoted. End-to-end automatic replacement still requires a verified incumbent, sufficient independent evaluation data, a passing candidate and ML-workflow cloud identity/configuration.

## Task ownership

| Task | Files |
|---|---|
| Collection | `src/data-collector/austin_los/ms5_task.py`, `fetch_public.py`, `snapshots.py` |
| Preprocessing and batch isolation | `src/data-processor/austin_los/ms5_data.py`, `batches.py`, `ms5_task.py` |
| From-scratch fitting | `src/model-training/austin_los/retrain.py` |
| Matched scoring and metric checks | `src/model-training/austin_los/promotion.py` |
| Artifact validation and persistence | `src/model-deploy/austin_los/release.py`, `storage.py`, `archive_task.py` |
| Model rollout | `src/model-deploy/austin_los/gke_release.py`, `scripts/gke/rollout.py` |
| Orchestration and CI decisions | `src/ml-workflow/austin_los/run_ms5.py`, `ci_report.py`, `pipeline_ms5.py`, `cli.py` |

The processor owns cohort policy in `configs/ms5.json`. Metric checks are implemented in `promotion.py`; training `configs/promotion.json` contains comparison tolerance, bootstrap settings and seed. The workflow configuration references these task configurations.

## Training and promotion

Historical replay uses real past data. Historical final-test animals remain excluded from candidate fitting but can appear in replay evaluation. Current training, validation and evaluation animals remain disjoint. Historical results are not fresh independent evidence and cannot authorize deployment.

Strict promotion excludes historical final-test animals from every split. It requires sufficient follow-up, minimum sample/event support, verified model provenance, same-batch comparison and consumption of the batch before scoring. The current complete-month boundary first permits November 2026 admissions, observed through March 1, 2027. Meeting that date alone does not guarantee adequate support or passing metrics.

The default main replay can train before those promotion conditions are met. A repeated run skips when effective inputs are unchanged; there is no minimum count of newly added rows that must accumulate before retraining. The evaluation month participates in the fingerprint so a newly mature month can be reconsidered.

## Main execution evidence

All runs below use commit `9e38bd6b26bf1fa3adadcdf7ea8900e3260cfc13` on main:

| Run | Result |
|---|---|
| [Real training, 49156589301](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589301) | Push-triggered; `simulated=false`, `historical_replay_completed`; Cox and LightGBM model packages and candidate metrics generated |
| [Repeated real run, 49157067151](https://github.com/schen0320/AC215_FurCast/actions/runs/49157067151) | Manually triggered; `skipped_no_meaningful_change` |
| [Application release, 49156589405](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589405) | CI and deployment succeeded on retry after correcting the provider reference to `github-main`; `deployed_and_healthy`; rollback rehearsal skipped |

The training run did not load an incumbent: `metrics.json` has `incumbent: null`. Its scores do not establish improvement over the deployed model, and no paired-bootstrap result is claimed. The application release kept existing model artifacts; it did not deploy the replay candidate. The scheduled trigger is configured but these runs do not demonstrate an observed scheduled execution.

## Storage and operation

Run directories are `outputs/austin-ms5/<namespace>/runs/<run_id>/`. The namespace separates real promotion, simulated and historical-replay state. Raw snapshots, processed matrices, models and code are first written locally.

With `--gcs-prefix`, the complete run is archived to `<prefix>/<namespace>/runs/<run_id>/` using create-only writes and checksum readback. The verified main replay did not enable GCS archiving. Its candidate models and reports are in GitHub Artifacts for 14 days; compact state is retained for 90 days. Runner-local raw and processed data are ephemeral.

Open Actions -> Austin ML workflow -> Run workflow -> main. Choose `mode=real`, `evaluation_purpose=historical-replay`, and `force=false`. Use `force=true` only for an intentional replay retrain. Choose `promotion` explicitly for strict eligibility checks; `--force` never bypasses them.

Inspect Summary and the `austin-ms5-<Actions-run-id>` artifact. `run.json` identifies the commit, purpose and split counts; `metrics.json` holds candidate/comparison scores; `gate.json` explains eligibility. An expected blocked/rejected decision can complete CI with `eligible=false`; execution errors still fail CI.

## Execution backend and remaining release prerequisites

Actions trains on its Ubuntu runner through `run_ms5.py`. KFP execution is available through `cli.py`, but the main Actions workflow does not submit Vertex jobs. The KFP DAG ends at archive, not GKE deployment.

Moving training to Vertex requires an immutable task image, exact workflow/branch WIF trust, job submission and service-account permissions, runtime data/image access, waiting for terminal completion, report retrieval and durable fingerprint/batch state. Submission success must not authorize deployment.

Existing application identity trust is specific to `m5-deploy.yml`; it does not authorize `austin-ml.yml`. The latter additionally requires its own configured identity, model-prefix permissions and `ENABLE_AUSTIN_GKE_DEPLOY` before a genuinely eligible model can be released.

See the [workflow runbook](../src/ml-workflow/austin_los/README.md), [metrics and thresholds](M5_ML_METRICS.md), and [main evidence index](evidence/ms5/austin/README.md).
