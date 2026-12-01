# Milestone 4 Test Documentation

FurCast tests isolated logic first, then service boundaries, then the staff intake workflow in a desktop browser. The automated suites use deterministic inputs so developers can reproduce the results without Firebase or GCP credentials, downloaded model weights, or a populated database.

## Testing strategy and tools

| Level | Tools | What the tests check |
| --- | --- | --- |
| Unit | Python `unittest`, pytest, Node.js test runner | The Python suites check request validation, prediction schemas, model adapters, and staff text rules. The React unit suite checks date handling, API requests and uploads, error mapping, and prediction and description display logic. |
| Integration | pytest, FastAPI `TestClient`, HTTPX, and local TCP servers | The suites check workspace authorization, intake creation and publishing, photo storage, request forwarding through the inference gateway, and API response contracts. |
| Browser with mocked API | Playwright, Chromium, and Mock Service Worker (MSW) | The browser checks animal details, navigation from monitoring to the dashboard, visible error and recovery states, and the photo score and breed results shown after upload. |
| System | Playwright, Chromium, and Docker Compose | The browser exercises the built React app through nginx and the Firebase backend-for-frontend (BFF). It signs in, uploads a photo, checks photo and breed results, publishes an intake, reopens its details, and verifies the saved photo and Austin predictions. |

The Compose suite runs seven containers (frontend, Firebase BFF, inference gateway, and four inference workers). Playwright supplies test responses for the Firebase sign-in endpoints. The BFF stores records and photos in memory, and the workers return deterministic predictions. Staff application requests still cross the actual frontend, BFF, and gateway HTTP boundaries. The screenshot records the resulting dashboard. [Browser evidence](../evidence/ms4/tests/dashboard-predictions.png)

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

## GitHub Actions and coverage evidence

The [M4 CI workflow](../../.github/workflows/m4-ci.yml) validates pushes and pull requests. It selects the checks affected by the change on development branches, and runs the full suite on `milestone4` pushes and pull requests targeting that branch. The `M4 CI Gate` fails if any required job fails or is unexpectedly skipped. Inspect the run for the commit under review to confirm the checks that ran.

Coverage.py measures backend line coverage across the legacy module API, distributed inference, Austin serving code, and Firebase BFF. The backend runner enforces a minimum of **50%** and exits with a failure if coverage falls below it.

| Actions artifact | Local output | Evidence |
| --- | --- | --- |
| `backend-reports` | `reports/ci/backend/` | Suite logs, `module-api.xml` (JUnit), `coverage.txt`, `coverage.xml`, and the HTML coverage report. |
| `react-reports` | `reports/ci/frontend/` | Lint, test, and build logs and browser artifacts. |
| `application-reports` | `build/ms4-browser/` | Compose logs and `dashboard-predictions.png`. CI also includes the system test log under `reports/ci/application/`. |

See the [CI evidence index](../evidence/ms4/tests/ci-results.md) for the tested commit, job results, downloadable artifacts, and the recorded coverage report.

## Component audit and commit hooks

See [the detailed component audit](../M4_COMPONENT_TEST_AUDIT_ZH.md) for data collection, preprocessing, all three models, deployment, API and frontend test classifications, commands and gaps. The latest CI also runs the existing Breed suite and all four Austin test directories. Install local hooks with `uv tool install pre-commit==4.3.0` then `pre-commit install --install-hooks`; the same checks run in CI.
