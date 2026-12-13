# Milestone 4 Test Documentation

FurCast tests isolated logic first, then service boundaries, then the staff intake workflow in a desktop browser. The automated suites use deterministic inputs so developers can reproduce the results without Firebase or GCP credentials, downloaded model weights, or a populated database.

## Testing strategy and tools

| Level | Tools | What the tests check |
| --- | --- | --- |
| Unit | Python `unittest`, pytest, Node.js test runner | The Python suites check request validation, prediction schemas, model adapters, and staff text rules. The React unit suite checks date handling, API requests and uploads, error mapping, and description draft rules: only staff-entered facts are sent, late AI responses never overwrite staff text, and staff edits drop the AI label. |
| Integration | pytest, FastAPI `TestClient`, HTTPX, and local TCP servers | The suites check workspace authorization, intake creation and publishing, photo storage, request forwarding through the inference gateway, and API response contracts. BFF tests also cover the daily Austin refresh (stale values are recomputed without changing the record revision; animals past day 60 or already exited are skipped; the schedule follows Chicago time across daylight saving changes), the `fields` list in `422` validation errors, and exit outcomes and adoption holds (availability counts, suggestion closing, locked exited records). |
| Browser with mocked API | Playwright, Chromium, and Mock Service Worker (MSW) | The browser checks animal details, navigation from monitoring to the dashboard, visible error and recovery states, putting an animal on hold and recording its outcome, and the photo score and breed results shown after upload. |
| System | Playwright, Chromium, and Docker Compose | The browser exercises the built React app through nginx and the Firebase backend-for-frontend (BFF). It signs in, uploads a photo, checks photo and breed results, publishes an intake, reopens its details, and verifies the saved photo and Austin predictions. |

The Compose suite runs six containers (the frontend, Firebase BFF, inference gateway, and the Breed, Pawpularity, and Austin workers). Playwright supplies test responses for the Firebase sign-in endpoints. The BFF stores records and photos in memory, and the workers return deterministic predictions. Staff application requests still cross the actual frontend, BFF, and gateway HTTP boundaries. The runner saves a dashboard screenshot with the application reports. [CI and browser evidence](../evidence/ms4/tests/ci-results.md)

See the [backend suite details](../ms4_backend_testing.md) and [browser suite details](frontend_testing.md) for individual entry points.

## Test locations

| Suite | Repository entry points |
| --- | --- |
| Backend unit and integration tests | [Module API](../../src/module-api/tests), [distributed inference](../../src/distributed-inference/tests), [Austin API](../../src/deploy/cloud-run/austin), and [Firebase BFF](../../src/firebase-bff/tests). [Backend runner](../../scripts/run_ms4_backend_tests.sh) |
| Frontend unit and browser tests | [React tests](../../src/frontend-app/my-app/tests) and the [frontend runner](../../scripts/ci/frontend.sh). |
| Browser system test | [System runner and fixtures](../../tests/ms4) and [test Compose configuration](../../compose.ms4-test.yaml). |

## Run the tests locally

Run the commands from the repository root. Use Bash, Python 3.12, uv, Node.js 24 (see [.nvmrc](../../src/frontend-app/my-app/.nvmrc)), npm, curl, and Docker with the Compose plugin. Docker is needed for the system suite. On Linux, Playwright can install missing browser system libraries with `playwright install --with-deps chromium`.

### Backend tests and coverage

```sh
uv sync --locked --project src/module-api --python 3.12
uv sync --locked --project src/model-training/austin_los --python 3.12
uv sync --locked --project src/firebase-bff --python 3.12
bash scripts/run_ms4_backend_tests.sh
```

### Frontend unit tests and Chromium checks with MSW

```sh
uv sync --locked --project src/module-api --python 3.12 --group browser
uv run --locked --project src/module-api --group browser playwright install chromium
npm ci --prefix src/frontend-app/my-app
bash scripts/ci/frontend.sh
```

The script runs ESLint and the Node.js tests, builds the frontend with Vite, and starts a preview at `http://127.0.0.1:4173` for the browser checks. Leave port 4173 available while it runs.

### Browser-to-API system test

Run this command with Docker running and Chromium installed.

```sh
PATH="$PWD/src/module-api/.venv/bin:$PATH" bash tests/ms4/run_compose_test.sh
```

The runner builds the fixture stack, starts it at `http://127.0.0.1:3000`, waits for the application and gateway, runs Playwright, saves the screenshot and logs, and stops the containers. If port 3000 is in use, set `FURCAST_MS4_TEST_PORT` before running it.

### Model, monitoring, and infrastructure suites

These suites need no cloud credentials or downloaded production weights. Docker must be running for the Breed and Pawpularity component suites.

```sh
uv sync --locked --project src/model-training/austin_los --python 3.12 --group ci
bash scripts/ci/austin-model.sh

bash scripts/ci/breed-model.sh
bash scripts/ci/training.sh preprocessing
bash scripts/ci/training.sh photo-training

python3 -m unittest discover -s ops/monitoring -p 'test_*.py' -v

uv sync --locked --project infrastructure/gcp --python 3.12
infrastructure/gcp/.venv/bin/python -m unittest discover -s infrastructure/gcp/tests -v
```

The Austin runner discovers the tests in [preprocessing](../../src/data-processor/austin_los/tests), [training](../../src/model-training/austin_los/tests), [deployment](../../src/model-deploy/austin_los/tests), and [workflow](../../src/ml-workflow/austin_los/tests); tests that need real-data assets skip and record the reason in the log. The Breed runner builds a [CPU test image](../../containers/e2e/breed.Dockerfile) for `linux/amd64` (ARM hosts need Docker emulation) and runs the [Breed tests](../../src/model-training/breed_identification/tests) without network access. The [monitoring tests](../../ops/monitoring/test_configure.py) check alert configuration with a mocked Google Cloud CLI; they do not create alerts or send notifications. The [infrastructure tests](../../infrastructure/gcp/tests) check the Pulumi topology without deploying.

### Pre-commit hooks

Install the hooks once per clone, with Node.js 24, Python 3.12, and uv available:

```sh
npm ci --prefix src/frontend-app/my-app
uv tool install pre-commit==4.3.0
pre-commit install --install-hooks
pre-commit run --all-files --show-diff-on-failure
```

The [hooks](../../.pre-commit-config.yaml) check merge markers, selected YAML and JSON files, Ruff lint for serving, BFF, monitoring, and CI Python code, Ruff formatting for `scripts/ci/` only, frontend ESLint, and shell syntax. They do not run the model or browser suites. If a hook changes a file, review the diff, stage it, and commit again.

## Coverage and reports

Coverage.py combines backend line coverage across distributed inference, the module API, all model-deploy modules, Austin serving code, and the Firebase BFF. The run fails below **70%** total line coverage ([`coverage.ini`](../../src/distributed-inference/coverage.ini)). The backend artifact includes a generated `test-gaps.md` listing modules and functions with missing coverage. See [M5 CI/CD](../M5_CICD.md) for the current container checks and deployment handoff. This measures code coverage, not model accuracy.

| Suite | Local output |
| --- | --- |
| Backend | `reports/ci/backend/`: suite logs, module API JUnit XML, `coverage.txt`, `coverage.xml`, and HTML coverage |
| Frontend | `reports/ci/frontend/`: lint, unit, build, and browser logs and screenshots |
| Browser system test | `build/ms4-browser/`: Compose logs and the dashboard screenshot |
| Model components | `reports/ci/austin-model/`, `reports/ci/breed-model/`, and `reports/ci/training-<component>/` |

`reports/` and `build/` are git-ignored, so local runs leave no files to commit.

Passing these suites shows that the fixture-based workflow, the code paths, and the offline checks work. It does not verify real Firebase sign-in, Firestore or GCS permissions, released model weights, cloud deployment, or model quality. The daily refresh is tested by calling the refresh function directly and checking the schedule calculation separately; no test waits for a real day to pass. For a check against the real services, see [real-service browser verification](frontend_testing.md#verify-with-firebase-gcs-and-the-released-models). The [CI evidence index](../evidence/ms4/tests/ci-results.md) records a verified run and its reports.

## Continuous integration

The [M4 CI workflow](../../.github/workflows/m4-ci.yml) runs the same suites on GitHub Actions, together with image builds, lint, and Compose validation. Pushes and pull requests select jobs from the changed paths. Pushes to `main` or `milestone4`, pull requests targeting them, manual runs, and merge queues run the full suite. The **M4 CI Gate** job passes only when every selected job succeeds. The [CI guide](../M4_CI_GUIDE.md) describes the selection rules, each job, the report artifacts, and how to read a run.
