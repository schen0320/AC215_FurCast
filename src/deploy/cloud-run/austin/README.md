# FurCast Austin LOS on Cloud Run

This deployment adds an authenticated HTTP adapter for Austin M1. It uses the
team's existing prediction schemas, preprocessing and inference code. The
adapter can be replaced separately when the team's API is ready.

## MS3 integration

This directory is the Cloud Run contribution on `milestone3-runcloud`, based
on `milestone3-gcpsetup`. The build uses the branch's shared Austin `uv.lock`
and two DVC pointers. The deployment and smoke scripts read project settings
from the team's existing [`config/gcp.env`](../../../../config/gcp.env).
See [predeployment verification](predeploy-verification.md) for the tested
image and real prediction, including the source revision used for that build.
See [live deployment verification](deployment-verification.md) for the Cloud
Run URL, deployed image, HTTPS test evidence, and redeployment commands.

The service reads `models/M1.joblib` from the directory tracked by
`results/austin_los/product_v1.dvc` and `train_fitted_preprocessor.joblib` from
`results/austin_los/austin_current_competing.dvc`. At startup it resolves both
objects under `gs://ac215-furcast/austin-los/files/md5/`, validates their hashes,
loads the pair with the existing artifact loader, and runs the sample prediction.
It starts listening on Cloud Run's `PORT` after the check passes.

## Build and deploy

Run from the repository root in a Bash terminal with the Google Cloud CLI,
such as Cloud Shell. The active Google identity must have permission to submit
Cloud Build jobs, deploy Cloud Run and use the runtime service account. The
Cloud Build identity needs write access to the existing Artifact Registry
repository. The runtime account needs read access to the two DVC manifests and
the two referenced GCS objects. Cloud Run uses its attached identity to read GCS.
Run the deployment only after the team confirms an approved billing arrangement.

```bash
bash src/deploy/cloud-run/austin/deploy.sh
```

The defaults come from `PROJECT_ID`, `REGION`, `AR_REPO`, `SERVICE_ACCOUNT`,
and `DATA_BUCKET` in `config/gcp.env`. The Austin DVC remote defaults to
`$DATA_BUCKET/austin-los`. To use a separate project, set `FURCAST_PROJECT`,
`FURCAST_REGION`, `FURCAST_AR_REPO`, `FURCAST_RUNTIME_ACCOUNT`, and
`AUSTIN_DVC_REMOTE` before running the script. The Artifact Registry path
must match the selected project and region.

Cloud Build uses a filtered Austin source context and pushes the image to the
existing registry. The deploy script uses the image digest and targets only
`furcast-austin-los`. An existing service with that name requires `--update`.
The default configuration requires an authorized caller, uses request-based
billing, and sets one request per instance and zero to two instances.

## Verify the image before deployment

Lecture 14's [Cloud Run walkthrough](https://github.com/dlops-io/serverless-deployment#part-2-deploy-a-translation-web-app)
tests the container first, then deploys a revision from the image. To check
the FurCast image locally, restore the approved artifacts with DVC and mount
the Austin results directory read-only:

```bash
uv run --locked --project src/model-training/austin_los dvc pull \
  results/austin_los/product_v1.dvc results/austin_los/austin_current_competing.dvc
docker build --platform linux/amd64 -f src/deploy/cloud-run/austin/Dockerfile -t furcast-austin-los:local .
docker run --rm -p 127.0.0.1:8080:8080 \
  --mount "type=bind,source=$PWD/results/austin_los,target=/model-files,readonly" \
  -e AUSTIN_MODEL_PATH=/model-files/product_v1/models/M1.joblib \
  -e AUSTIN_PREPROCESSOR_PATH=/model-files/austin_current_competing/train_fitted_preprocessor.joblib \
  furcast-austin-los:local
```

Use the local calls below in a second terminal. Cloud Build uses the same
Dockerfile and lockfile. On Cloud Run the attached service account supplies
Application Default Credentials, as shown in the [identity tutorial](https://github.com/dlops-io/serverless-deployment#part-3-give-the-web-app-access-to-agent-platform).

## API and smoke test

See the [Austin API behavior contract](../../../../docs/austin_api_behavior_contract.md)
for input/output formats, example requests, status codes, test evidence, and the
distinction between locally implemented routes and the verified cloud revision.

| Method | Path | Contract |
| --- | --- | --- |
| `GET` | `/health` | Returns `{"status":"ready"}` after the startup prediction passes. |
| `POST` | `/predict` | Accepts one Austin JSON record and returns the repository's `PredictionOutput`. |
| `POST` | `/predict/adoption` | Returns `episode_id`, `days_in_shelter`, `horizon_days`, and `p_adopt_next30`. |
| `POST` | `/predict/remaining-stay` | Returns `episode_id`, `days_in_shelter`, and `remaining_stay`. |

All three prediction routes accept the same input and use the same model pair.
An interactive client can call `/predict/adoption` for an adoption-probability
action and `/predict/remaining-stay` for a remaining-stay action. When both
outputs are needed together, use `/predict` to avoid running inference twice.
The separate routes preserve the existing validation, authentication, and error
handling. They become available on Cloud Run after deploying the updated image;
the historical deployment verification below does not verify these new routes.

See [`sample_request.json`](sample_request.json) for the full request and
[`docs/austin_model_input_output.md`](../../../../docs/austin_model_input_output.md)
for field and output semantics. `p_adopt_next30` is the probability of adoption
in the next 30 days, conditional on still being in the shelter at the request's
`days_in_shelter`. `remaining_stay` contains an estimated median until any exit
or a lower bound if the median falls beyond the prediction window.
Malformed JSON returns `400`, invalid fields return `422`, and inference
failures return `500`.

After the deployment reports a ready revision, run this with an identity that
has Cloud Run Invoker on the service:

```bash
bash src/deploy/cloud-run/austin/smoke.sh
```

The script prints the HTTPS endpoint and actual prediction response, checks
the prediction output, and expects HTTP `422` for an invalid record. Capture
the successful run for the MS3 evidence. The project owner can grant approved
teaching staff Cloud Run Invoker on this service through its Permissions tab.
Share the service URL and smoke command with authorized reviewers.

## Tests and logs

`test_endpoint_unit.py` tests both routes in isolation without opening sockets:
response fields, validated input, rejection before inference, and generic errors.
`test_endpoint_integration.py` starts a real local HTTP server and integrates
input validation, the production competing-risk output conversion, and JSON
serialization. Its analytical curves verify the conditional adoption probability,
remaining-stay median, beyond-window lower bound, and days 0/60 compatibility
with `/predict`. It uses no trained artifacts or cloud credentials; it does not
verify model loading, GCS, Cloud Run IAM, or the deployed revision.

Run either layer separately in the shared Austin environment:

```bash
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin -p 'test_endpoint_unit.py' -v
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin -p 'test_endpoint_integration.py' -v
```

```bash
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin -v

gcloud run services logs read furcast-austin-los \
  --project ac215-508611 --region us-central1 --limit 30
```

The unit tests exercise the repository schema, HTTP status handling and DVC
object selection with controlled test data. The deployed smoke test verifies
the actual model, container startup, service identity, and authenticated access.
Cloud Logging includes startup status and request path/status, plus Cloud Run's
request latency and response codes. When startup fails, inspect the revision
logs for GCS access errors, missing DVC objects, or dependency incompatibility.

For a local inference check, use the trusted pair from this snapshot. From
the repository root, set `AUSTIN_MODEL_PATH` and `AUSTIN_PREPROCESSOR_PATH` to
the two restored files and run `server.py` in the locked Austin environment:

```bash
uv run --locked --project src/model-training/austin_los \
  python src/deploy/cloud-run/austin/server.py
```

In another terminal, call the same API on port 8080:

```bash
curl -fsS http://localhost:8080/health
curl -fsS -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json \
  http://localhost:8080/predict
```

## Replace the temporary API

Package the teammate's API to listen on `0.0.0.0:$PORT` and expose a readiness
route. Preserve `/health`, `/predict` and the response contract for a drop-in
replacement, or update the probe and caller tests to match the new contract.
Build its image and deploy a revision to the same Cloud Run service with the
existing identity and access policy. To use this script for that rollout,
update the Dockerfile and build context, then run `deploy.sh --update`.
Verify the new revision with a real prediction and keep the previous revision
available for a traffic rollback.
