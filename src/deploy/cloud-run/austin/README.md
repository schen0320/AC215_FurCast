# Part 2 — Deploy the service

**[MS3 change]** The Austin API runs on the `furcast-austin-los`
Cloud Run service. It serves Austin M1 (`cox_cs`) for remaining stay and the
MS3 LightGBM landmark model for adoption probability. The other model
endpoints are documented in the [local module API guide](../../../module-api/README.md).

## 2.1 Model artifacts and runtime identity

This directory is the Cloud Run contribution on `milestone3-runcloud`, based
on `milestone3-gcpsetup`. The build uses the branch's shared Austin `uv.lock`
and two DVC pointers. The deployment and smoke scripts read project settings
from the team's existing [`config/gcp.env`](../../../../config/gcp.env).
See the [original Cox-only predeployment check](predeploy-verification.md) for
the initial container test and source revision.
See [live deployment verification](deployment-verification.md) for the Cloud
Run URL, deployed image, HTTPS test evidence, and redeployment commands.

For remaining stay, the service reads `models/M1.joblib` from the directory tracked by
`results/austin_los/product_v1.dvc` and `train_fitted_preprocessor.joblib` from
`results/austin_los/austin_current_competing.dvc`. At startup it resolves both
objects under `gs://ac215-furcast/austin-los/files/md5/` and checks their hashes.

For adoption, `AUSTIN_ADOPTION_MODEL_URI` defaults to
`$DATA_BUCKET/models/austin_los/lgbm/dgc7360k`. The loader reads `model.joblib`,
`preprocessor.joblib` and `schema.json`. It checks the preprocessor SHA-256 and
matches the ordered features against the model and schema. The preprocessor
produces 90 columns. The training code appends `landmark_day` and
`age_at_landmark_days`. Both predictions must pass the startup sample before
the server listens on `PORT`.

## 2.2 Build, test and deploy

Run from the repository root in Cloud Shell. The deployer needs write access to
the existing Artifact Registry repository, permission to deploy Cloud Run, and
permission to use the runtime service account. The runtime account needs read
access to the DVC objects and the LightGBM artifact directory. The project,
region, registry, account and data bucket come from `config/gcp.env`.

Test the image using the instructions below. Then tag and push the same image
from Cloud Shell, and deploy its immutable digest. For the current service,
use `--update`. `FURCAST_DEPLOY_TAG` creates a URL for testing the new revision
before moving traffic. An update preserves the service's IAM policy.

```bash
source config/gcp.env
sha=$(git rev-parse --short HEAD)
gcloud auth configure-docker "${AR_REPO%%/*}" --quiet
image="$AR_REPO/furcast-austin-los:ms3-$sha"
docker tag furcast-austin-los:local "$image"
docker push "$image"
digest=$(gcloud artifacts docker images describe "$image" --project "$PROJECT_ID" \
  --format='value(image_summary.digest)')
FURCAST_IMAGE="$AR_REPO/furcast-austin-los@$digest" \
  FURCAST_DEPLOY_TAG="ms3-$sha" FURCAST_SOURCE_REVISION="$sha" \
  bash src/deploy/cloud-run/austin/deploy.sh --update

service=furcast-austin-los
state=$(gcloud run services describe "$service" --project "$PROJECT_ID" --region "$REGION" --format=json)
revision=$(jq -er --arg tag "ms3-$sha" '.status.traffic[] | select(.tag == $tag) | .revisionName' <<< "$state")
tag_url=$(jq -er --arg tag "ms3-$sha" '.status.traffic[] | select(.tag == $tag) | .url' <<< "$state")
FURCAST_ACCESS=public FURCAST_URL="$tag_url" bash src/deploy/cloud-run/austin/smoke.sh &&
  gcloud run services update-traffic "$service" --project "$PROJECT_ID" --region "$REGION" \
    --remove-tags "ms3-$sha" --to-revisions "$revision=100" &&
  FURCAST_ACCESS=public bash src/deploy/cloud-run/austin/smoke.sh
```

When `FURCAST_IMAGE` is omitted, the script builds and pushes the image using
Cloud Build, which requires separate build permissions and may incur build
charges. The service uses request-based billing with one request per instance,
1 vCPU, 1 GiB RAM, a 60-second timeout, and zero to two instances. The Austin
DVC remote defaults to `$DATA_BUCKET/austin-los`.

## Verify the image before deployment

Lecture 14's [Cloud Run walkthrough](https://github.com/dlops-io/serverless-deployment#part-2-deploy-a-translation-web-app)
tests the container first, then deploys a revision from the image. To check
the FurCast image locally, restore the Cox artifacts with DVC and download the
LightGBM model with its matching preprocessor and schema:

```bash
uv run --locked --project src/model-training/austin_los dvc pull \
  results/austin_los/product_v1.dvc results/austin_los/austin_current_competing.dvc
lgbm_dir=$(mktemp -d)
lgbm_uri=gs://ac215-furcast/models/austin_los/lgbm/dgc7360k
gcloud storage cp "$lgbm_uri/model.joblib" "$lgbm_uri/preprocessor.joblib" "$lgbm_uri/schema.json" "$lgbm_dir/"
chmod a+rx "$lgbm_dir"
chmod a+r "$lgbm_dir/"{model.joblib,preprocessor.joblib,schema.json}
docker build --platform linux/amd64 -f src/deploy/cloud-run/austin/Dockerfile -t furcast-austin-los:local .
docker run --rm -p 127.0.0.1:8080:8080 \
  --mount "type=bind,source=$PWD/results/austin_los,target=/model-files,readonly" \
  --mount "type=bind,source=$lgbm_dir,target=/adoption-model,readonly" \
  -e AUSTIN_MODEL_PATH=/model-files/product_v1/models/M1.joblib \
  -e AUSTIN_PREPROCESSOR_PATH=/model-files/austin_current_competing/train_fitted_preprocessor.joblib \
  -e AUSTIN_ADOPTION_MODEL_DIR=/adoption-model \
  furcast-austin-los:local
```

Use the local calls below in a second terminal. Cloud Build uses the same
Dockerfile and lockfile. On Cloud Run the attached service account supplies
Application Default Credentials, as shown in the [identity tutorial](https://github.com/dlops-io/serverless-deployment#part-3-give-the-web-app-access-to-agent-platform).

## 2.3 Access the API and verify the deployment

See the [Austin API behavior contract](../../../../docs/austin_api_behavior_contract.md)
for input/output formats, example requests, status codes and test evidence.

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
handling. See the [release evidence](deployment-verification.md) for online checks.

See [`sample_request.json`](sample_request.json) for the full request and
[`docs/austin_model_input_output.md`](../../../../docs/austin_model_input_output.md)
for field and output semantics. `p_adopt_next30` is the probability of adoption
in the next 30 days, conditional on still being in the shelter at the request's
`days_in_shelter`. `remaining_stay` contains an estimated median until any exit
or a lower bound if the median falls beyond the prediction window.
Malformed JSON returns `400`, invalid fields return `422`, and inference
failures return `500`.

The current service accepts public requests. After the deployment reports a
ready revision, teaching staff can run the checks with the service URL:

```bash
FURCAST_ACCESS=public FURCAST_URL=https://furcast-austin-los-kfdpaun62a-uc.a.run.app \
  bash src/deploy/cloud-run/austin/smoke.sh
```

The script verifies readiness, all three prediction endpoints, agreement
between split and combined outputs, and invalid input. In public mode the
requests use no token. For a private service, use `FURCAST_ACCESS=private`
with a caller who has Cloud Run Invoker. That mode also verifies anonymous
requests are denied.

## 2.4 Tests and logs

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
the actual model, container startup and service access.
Cloud Logging includes startup status and request path/status, plus Cloud Run's
request latency and response codes. When startup fails, inspect the revision
logs for GCS access errors, missing DVC objects, or dependency incompatibility.

For local inference without Docker, set `AUSTIN_MODEL_PATH` and
`AUSTIN_PREPROCESSOR_PATH` to the restored Cox files and
`AUSTIN_ADOPTION_MODEL_DIR` to the downloaded LightGBM directory. Run
`server.py` from the repository root in the locked Austin environment:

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

To roll back, use `gcloud run services update-traffic` with the previous
verified revision in `--to-revisions PREVIOUS_REVISION=100` and run the checks
appropriate to that revision.
