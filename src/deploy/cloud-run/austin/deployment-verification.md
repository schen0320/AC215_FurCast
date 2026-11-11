# Austin Cloud Run deployment

The `furcast-austin-los` service is live in project `ac215-508611` and region
`us-central1`. Revision `furcast-austin-los-00001-759` received 100% of traffic
at verification. Callers need Cloud Run Invoker. Teaching staff access is
pending the team's approval to grant it.

- [Service URL](https://furcast-austin-los-kfdpaun62a-uc.a.run.app)
- [HTTPS test and Cloud Logging screenshot](evidence/cloud-run-https.jpg)
- Source commit `65e5a7db584c3184b97d1fe4bbbd9757a7c587ca`
- Image `us-central1-docker.pkg.dev/ac215-508611/furcast215/furcast-austin-los@sha256:836f32ce5830ce0156469c4b87ef1a5310e6773cc4dc108b3ca3ccda8a27c908`

## Live checks

The release image was built for `linux/amd64` and tested in Cloud Shell with
the two DVC artifacts before it was pushed to Artifact Registry and deployed
by digest. The deployed service read the same Austin M1 model and fitted
preprocessor from GCS using its attached service account.

| HTTPS request | Result |
| --- | --- |
| Authenticated `GET /health` | `200`, ready |
| Authenticated `POST /predict` with [`sample_request.json`](sample_request.json) | `200`, `p_adopt_next30` 0.237082432622, median remaining stay 47 days |
| Authenticated `POST /predict` with `{}` | `422` |
| `GET /health` without an identity token | `403` |

The online prediction matched the local container result. Cloud Logging recorded
the successful prediction at `2026-11-08T18:04:13.693594Z`, with HTTP `200` and
latency `0.020658949s`. The log entry insert ID is `6af0b99d000af22ff1be3f46`.

## Redeploy and verify

From the repository root in Cloud Shell, an authorized deployer can redeploy
the verified digest with the following settings. This reuses the registry
image. To build a new revision from changed source, first follow the local
image test in the [deployment guide](README.md), then run
`bash src/deploy/cloud-run/austin/deploy.sh --update` with Cloud Build access.

```bash
source config/gcp.env
image="$AR_REPO/furcast-austin-los@sha256:836f32ce5830ce0156469c4b87ef1a5310e6773cc4dc108b3ca3ccda8a27c908"
gcloud run deploy furcast-austin-los --project "$PROJECT_ID" --region "$REGION" \
  --image "$image" --service-account "$SERVICE_ACCOUNT" \
  --invoker-iam-check --no-allow-unauthenticated \
  --update-env-vars "AUSTIN_DVC_REMOTE=${DATA_BUCKET%/}/austin-los" \
  --port 8080 --cpu 1 --memory 1Gi --cpu-throttling --no-cpu-boost \
  --concurrency 1 --timeout 60s --min-instances 0 --max-instances 2 \
  --update-labels 'component=austin-los,source-revision=65e5a7d' \
  --startup-probe 'httpGet.path=/health,httpGet.port=8080,periodSeconds=10,timeoutSeconds=2,failureThreshold=18'
bash src/deploy/cloud-run/austin/smoke.sh
```

To reproduce the logging check, run `gcloud run services logs read
furcast-austin-los --project ac215-508611 --region us-central1 --limit 30`
after the smoke test and look for the successful prediction request.
