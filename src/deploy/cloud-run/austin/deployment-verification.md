# Austin Cloud Run release verification

**[MS3 change]** The `furcast-austin-los` service in `ac215-508611` (`us-central1`)
serves the Austin API from commit `59f8a988755e8450f88a5f1fbfdb7c7240bf412a`.
Revision `furcast-austin-los-00002-xax` received 100% of service traffic at
verification on 2026-11-11 at 17:35:51 UTC.

| Setting | Value |
| --- | --- |
| HTTPS URL | <https://furcast-austin-los-kfdpaun62a-uc.a.run.app> |
| Access | Public invocation through the pre-existing service IAM binding |
| Image digest | `us-central1-docker.pkg.dev/ac215-508611/furcast215/furcast-austin-los@sha256:fe7fdb1354af5b5086e0532c6694ec844234a53a15d283a81e1a7bbe2b1402df` |
| Runtime identity | `furcast-ml@ac215-508611.iam.gserviceaccount.com` |
| Resource limits | Request-based billing, 1 vCPU, 1 GiB RAM, 0–2 instances, concurrency 1, timeout 60 seconds |
| Startup | HTTP `/health` on port 8080 after the sample prediction passes |

## Live checks

Cloud Shell built the `linux/amd64` image with the locked Austin dependencies.
All 15 unit and integration tests passed in the container. A second run
mounted the real Austin M1 model and fitted preprocessor after verifying the
two DVC file hashes, then exercised all three prediction endpoints. The same
image was pushed to Artifact Registry and deployed by digest. The Cloud Run
revision used its runtime identity to load the same artifacts from GCS.

The tagged revision passed the live checks before traffic moved. The same
checks passed at the permanent URL after traffic moved, with no identity token.
The before and after IAM bindings matched, and the cloud response matched the
local response for the checked-in [sample request](sample_request.json).

| Request | Observed response |
| --- | --- |
| `GET /health` | `200`, `{"status":"ready"}` |
| `POST /predict` | `200`, adoption probability `0.23708243262201018` and median remaining stay `47` days |
| `POST /predict/adoption` | `200`, same adoption probability as `/predict` |
| `POST /predict/remaining-stay` | `200`, same remaining stay as `/predict` |
| `POST /predict` with `{}` | `422` |

![Austin HTTPS predictions and Cloud Logging](../../../../docs/evidence/ms3/cloud-run/austin-https.jpg)

## Request logs

Cloud Logging recorded these successful requests at the permanent HTTPS URL
on 2026-11-11 UTC. The latency values are individual request measurements.

| Path | Status | Time (UTC) | Latency | Log insert ID |
| --- | --- | --- | --- | --- |
| `/predict` | 200 | `17:35:47.712916` | `15.756 ms` | `6af4a773000b2931478c7ab9` |
| `/predict/adoption` | 200 | `17:35:47.826553` | `14.417 ms` | `6af4a773000cddbd1a643349` |
| `/predict/remaining-stay` | 200 | `17:35:47.934944` | `15.546 ms` | `6af4a773000e8b07d9a9245b` |

See the [deployment guide](README.md) for building, deploying and rolling
back. The previous revision `furcast-austin-los-00001-759` is available for
traffic rollback. Its [earlier HTTPS evidence](evidence/cloud-run-https.jpg)
records the original `/predict` implementation.
