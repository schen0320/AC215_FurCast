# Austin Cloud Run release verification

The Austin service `furcast-austin-los` in `ac215-508611` (`us-central1`) served 100% of traffic on revision `furcast-austin-los-00004-qeg` at 20:21 UTC on November 11, 2026.

| Setting | Value |
| --- | --- |
| Public HTTPS URL | <https://furcast-austin-los-kfdpaun62a-uc.a.run.app> |
| Source commit | `d207fc7ca6a0bb6ae87276a4eecfd6df92b77eda` |
| Image digest | `us-central1-docker.pkg.dev/ac215-508611/furcast215/furcast-austin-los@sha256:f1a0b7afda7a827d82d69c4aa7551bd9d33ec212ab0f3fdfbd603b7fedfd18db` |
| Adoption model | LightGBM `dgc7360k` with its 90-column preprocessor and two landmark features |
| Remaining-stay model | Cox M1 with its DVC-tracked 86-column preprocessor |
| Runtime identity | `furcast-ml@ac215-508611.iam.gserviceaccount.com` |
| Runtime limits | Request-based billing, 1 vCPU, 1 GiB RAM, 0–2 instances, concurrency 1, timeout 60 seconds |

## Live checks

All 17 tests passed in the release container. In Cloud Shell we checked the artifact hashes, ran the container with both model pairs and compared its responses with the direct model predictions. The same image was pushed and deployed by digest. The tagged revision passed before traffic moved, and the permanent URL passed afterward. The service IAM policy was the same before and after deployment.

| Days already in care | LightGBM adoption probability | Cox median remaining stay |
| ---: | ---: | --- |
| 0 | `0.21880419418327293` | 28 days |
| 14 | `0.25959706954006706` | 47 days |
| 30 | `0.24335657582934012` | 46 days |
| 60 | `0.2299827034600173` | At least 30 days |

These checks use the same [sample intake record](sample_request.json) with different `days_in_shelter` values. An additional local test covered null intake age. The public smoke test checked `/health` and all three prediction routes, matched the split responses to `/predict`, and returned `422` for empty input.

![Public HTTPS predictions and Cloud Logging](../../../../docs/evidence/ms3/cloud-run/austin-lightgbm-https.jpg)

## Request logs

The [Cloud Logging export](../../../../docs/evidence/ms3/cloud-run/austin-lightgbm-logs.json) contains the startup entry and all five requests in the recorded verification, including timestamp, route, status, latency and insert ID. It also contains the matching public responses and the comparison to direct model inference. The three successful prediction requests took 31.7–34.6 ms in these individual observations.

See the [deployment guide](README.md) to rebuild, redeploy or roll back. The preceding Cox-only revision was `furcast-austin-los-00002-xax`.
