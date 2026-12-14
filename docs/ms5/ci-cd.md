# CI/CD pipeline

When we merged [PR #25](https://github.com/schen0320/AC215_FurCast/pull/25) on December 14, 2026, GitHub Actions tested the merge commit `1143dd8` and deployed it to Google Kubernetes Engine (GKE). [All 16 jobs passed](https://github.com/schen0320/AC215_FurCast/actions/runs/49225998236). Each of the six services had one ready replica, and the public health endpoint returned HTTP 200 on the first attempt.

## 1. Unit tests by container

[The CI workflow](../../.github/workflows/m5-ci.yml) runs the full suite on every pull request. The [test selector](../../scripts/ci/impact.py) applies path filters only to ordinary branch pushes. The required **M5 CI Gate** rejects failures and unexpected skips.

| Service | Where the tests run | What they check |
| --- | --- | --- |
| Frontend | Node build stage of the frontend image | React application logic with `npm test`. Playwright also exercises the UI in Chromium. |
| Firebase backend for frontend (BFF) | BFF image | Permissions, workspace membership, photo uploads, publishing and text generation |
| Gateway | Gateway image | Request validation, routing and worker errors |
| Breed | Breed image | Worker startup, image handling and the breed prediction adapter |
| Pawpularity | Pawpularity image | Worker startup, photo scoring and response formatting |
| Austin | Austin image | Worker startup, adoption prediction inputs and the model adapter |

The [container test script](../../scripts/ci/container-unit.sh) runs the BFF, gateway, worker and collector tests with networking disabled. The serving tests replace model constructors so they can exercise the adapters without downloading model weights.

The data collector tests cover snapshot hashes, publication and failed collection. The Pawpularity preprocessing and training images each run their own [test suite](../../scripts/ci/training.sh). We run the [Breed pipeline tests](../../scripts/ci/breed-model.sh) in a CPU test image and the [Austin pipeline tests](../../scripts/ci/austin-model.sh) in a locked Python environment. The legacy PetFinder containers are outside the six-service application.

## 2. API integration on every pull request

[PR #25 ran all 15 CI jobs](https://github.com/schen0320/AC215_FurCast/actions/runs/49225485243). We test the API at three levels.

- [Request tests](../../src/module-api/tests/test_integration.py) submit adoption data and image uploads. They check that invalid input never reaches a worker, a worker failure returns HTTP 503, and a timeout returns HTTP 504 and removes temporary files.
- [HTTP tests](../../src/module-api/tests/test_system.py) start a local server and send real requests to the adoption, breed and Pawpularity routes. For example, a photo submitted to `/predict/pawpularity` must return `display_score_1_100`.
- The [six-container browser test](https://github.com/schen0320/AC215_FurCast/actions/runs/49225998236/job/151438500853) signs in as a staff member, uploads a photo, publishes a listing and requests Austin predictions. It uses a test identity, in-memory storage and deterministic workers. Live Firebase sign-in, cloud writes and model accuracy require separate checks.

## 3. Deployment after a merge to main

A push to `main` starts the [GKE release workflow](../../.github/workflows/m5-deploy.yml). It reruns CI on the merge commit. Once the gate passes, the deployment job in the `gke-demo` environment authenticates through Workload Identity Federation, builds six images and deploys them by digest to the `furcast` namespace on `furcast-demo`. The workflow checks the head of `main` before publishing and again before applying manifests to guard against deploying a superseded commit.

Kubernetes reported all six deployments ready during [an earlier rollout](https://github.com/schen0320/AC215_FurCast/actions/runs/49193779199), but the public endpoint returned HTTP 503. The rollout script restored the previous release. We added [bounded retries](../../scripts/gke/check_public_health.py) to allow time for public routing to catch up. The check requires HTTP 200 and JSON `status=ok` within 12 attempts, with five seconds between attempts and a ten-second request timeout. If the rollout check exhausts its attempts, the release fails and the script restores the previous deployment.

[Rollout log and job results](../evidence/ms5/ci/README.md) · [Deployment settings](../M5_CD_SETUP.md) · [Model promotion criteria](../M5_ML_METRICS.md)

## 4. Backend coverage and remaining gaps

The [backend job](https://github.com/schen0320/AC215_FurCast/actions/runs/49225998236/job/151438500672) covered **2,116 of 2,941 executable lines (71.95%)**, above the [70% minimum](../../src/distributed-inference/coverage.ini). This combined figure covers the BFF, Module API, distributed inference, Austin Cloud Run serving and model deployment code. It excludes tests, frontend code and notebooks.

The [coverage report](test-gaps.md) lists the 825 missed lines by module and identifies 70 untested and 70 partially covered functions, including nested functions. For example, the in-memory store bypasses `FirebaseStore.accept_invite` and `FirebaseStore.remove_member`. The Austin artifact tests exercise only part of `fetch_dvc_file`. The separate staff text smoke script had no executed lines.

The following commands reproduce the backend checks from the repository root on Linux with Python 3.12 and uv.

```sh
uv sync --locked --project src/module-api --python 3.12
uv sync --locked --project src/firebase-bff --python 3.12
uv sync --locked --project src/model-training/austin_los --python 3.12 --group ci
bash scripts/run_ms4_backend_tests.sh
```

The backend job uploads `backend-reports` with suite logs, HTML, XML, JSON and a function-level gap report for the tested commit.
