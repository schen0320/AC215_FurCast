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

## MS5 release preparation, storage and model rollout

Tasks owned here:

- `release.py`: verify paired artifacts, call training-owned evaluation, serving smoke, release/deployment plan.
- `storage.py`: seal local archives; create-only GCS upload; download/read-back SHA256; safe restoration.
- `gke_release.py`: gated model release handoff to the GKE rollout implementation.
- `archive_task.py`: assemble KFP outputs into the same portable archive layout as the local workflow.
- `provenance.py`: capture executable source, lockfiles and installed package versions, excluding credentials/data.
- `audit_incumbent.py`: read existing Cloud Run bindings and baseline GCS evidence; never deploy or read old test labels.

```bash
# Local release evaluation; no GKE call. Add a trusted --incumbent-uri and durable --state-uri for real KFP use.
uv run --locked --project src/model-training/austin_los python -m los_cox_deploy.release \
  --prepared outputs/austin-task-demo/prepared --candidate outputs/austin-task-demo/candidate \
  --out outputs/austin-task-demo/evaluated --run-id manual-demo \
  --config src/model-training/austin_los/configs/promotion.json

# Explicit cloud writes: use an already authorized bucket/prefix and Application Default Credentials.
uv run --locked --project src/model-training/austin_los python -m los_cox_deploy.storage publish \
  --run-dir outputs/austin-ms5/simulated/runs/<RUN_ID> \
  --uri gs://ac215-furcast/austin/ms5/simulated/runs/<RUN_ID>

# Restore to a NEW directory; verify every listed file before reporting success.
uv run --locked --project src/model-training/austin_los python -m los_cox_deploy.storage restore \
  --uri gs://ac215-furcast/austin/ms5/simulated/runs/<RUN_ID> --out outputs/austin-restored/<RUN_ID>

# Read-only baseline investigation, using existing ADC; no secret values printed.
uv run --locked --project src/model-training/austin_los python -m los_cox_deploy.audit_incumbent \
  --out outputs/austin-baseline-audit-<UNIQUE_ID>
```

Cloud archive layout is `gs://<bucket>/<prefix>/<namespace>/runs/<run_id>/`.
It contains raw snapshots, processed matrices/labels, exact frozen batch, model pairs, comparison incumbent
when supplied, evaluation reports, source/config/lock snapshot and environment versions. Files are written
with `if_generation_match=0`. An existing object is accepted only after its downloaded SHA256 matches.
`archive-manifest.json` is uploaded **last**; without it the prefix is not a committed archive.
`publication.json` records verified object generations locally after upload. It is a receipt, excluded from
its own archive hash. Restore pins each download generation and checks SHA256 and length. Local source
mutation, conflicting remote bytes or a failed upload cannot advance local completed/approved pointers.

Strict real promotion evaluation across runners reserves `<prefix>/real/batches/<month>/consumed.json` with a create-only write
before exposing scores. A failed/interrupted evaluation remains consumed; do not delete the claim to try a
modified model on the same test. Local runs also maintain a lock and batch state. Simulation is separated.
GCS archive upload does not change W&B aliases, the Cloud Run service, Kubernetes or a deployed pointer.

The default historical baseline clues are DVC `product_v1/models/M1.joblib` for Cox and
`gs://ac215-furcast/models/austin_los/lgbm/dgc7360k` for LightGBM. A W&B production alias or latest experiment
is not sufficient evidence of runtime identity. `audit_incumbent.py` saves generation-pinned downloads and
reports `baseline_verified: false`: configuration reads do not attest in-memory bytes or prove exact Cox
fit membership. The release gate requires complete hashed train+validation provenance and a trusted baseline
manifest; do not fabricate either. GKE release integrity checks do not reconstruct missing historical fit membership.

Namespaces separate `real`, `simulated` and historical-replay runs. Main replay currently saves
candidates and reports in GitHub Artifacts; complete GCS archiving requires an explicit prefix.
The verified main application rollout retained existing model artifacts. No successful main
replay-candidate promotion or main rollback rehearsal is claimed. See the
[main evidence index](../../../docs/evidence/ms5/austin/README.md).

`deployment-plan.json` is a handoff, not a deployment. It contains release hash, model compatibility and
eligibility, plus outstanding pinned-image, previous-release, readiness, prediction and rollback checks.


MS5 historical replay is explicitly separated from real promotion. See
[workflow replay instructions](../../ml-workflow/austin_los/README.md#evaluation-purposes).
Replay uses real past data, may reuse historical evaluation animals only for evaluation,
and can never authorize deployment. Training remains from scratch. When an incumbent is supplied, both releases are
scored on the same rows using their own preprocessing. Without one, candidate metrics
can still be recorded, but deployment eligibility fails closed.
