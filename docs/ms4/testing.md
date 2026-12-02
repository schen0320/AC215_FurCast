# Milestone 4 Test Documentation

FurCast tests isolated logic first, then service boundaries, then the staff intake workflow in a desktop browser. The automated suites use deterministic inputs so developers can reproduce the results without Firebase or GCP credentials, downloaded model weights, or a populated database.

## Testing strategy and tools

| Level | Tools | What the tests check |
| --- | --- | --- |
| Unit | Python `unittest`, pytest, Node.js test runner | The Python suites check request validation, prediction schemas, model adapters, and staff text rules. The React unit suite checks date handling, API requests and uploads, error mapping, and prediction and description display logic. |
| Integration | pytest, FastAPI `TestClient`, HTTPX, and local TCP servers | The suites check workspace authorization, intake creation and publishing, photo storage, request forwarding through the inference gateway, and API response contracts. |
| Browser with mocked API | Playwright, Chromium, and Mock Service Worker (MSW) | The browser checks animal details, navigation from monitoring to the dashboard, visible error and recovery states, and the photo score and breed results shown after upload. |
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

## Continuous integration

The [M4 CI workflow](../../.github/workflows/m4-ci.yml) connects the existing component tests to GitHub Actions. It provides affected-path selection, locked test environments, container checks, test reports, and a final aggregate gate. The current extension adds local commit hooks, a dedicated Breed regression job, and all four Austin test directories. BFF coverage is installed from its dependency lock; Austin's `ci` dependency group supplies KFP for workflow compilation tests.

### When checks run

Pushes and pull requests trigger the workflow automatically. The [selection script](../../scripts/ci/impact.py) maps changed files to jobs and downstream checks:

| Change or event | Checks selected |
| --- | --- |
| React application | Frontend and Compose application checks. |
| Firebase BFF or its test fixtures | Backend, frontend, infrastructure, and Compose application checks. |
| Austin preprocessing, training, deployment, or workflow | Austin regressions, backend, Austin image, and Compose application checks. |
| Breed component | Breed regressions, backend, Breed image, and Compose application checks. |
| Pawpularity component | Preprocessing and training guards, backend, Pawpularity image, and Compose application checks. |
| Shared CI/configuration or an unmapped path | Full suite, to avoid silently missing affected components. |
| Push to `main` or `milestone4`, or PR targeting either branch | Full suite. |
| Manual run, merge queue, new branch, or unavailable diff | Full suite. |

The selection/policy job runs on every workflow invocation. General documentation-only changes can skip component jobs; changes under `docs/ms4/` also select frontend, backend, and application checks. Inspect `ci-selection-plan` or the run summary for the exact plan rather than assuming every green run executed every test.

The [gate](../../scripts/ci/gate.py) runs even if a dependency fails. It requires selection and policy checks to succeed, rejects incomplete plans, and fails when a selected job fails, is cancelled, or is unexpectedly skipped. Only planned skips are accepted. [Policy tests](../../scripts/ci/tests/test_policy.py) cover selection and gate behavior.

### Jobs and implementation

| Job | Implementation and scope |
| --- | --- |
| Policy and hooks | [Hook configuration](../../.pre-commit-config.yaml), [shell syntax wrapper](../../scripts/ci/check_shell.py), and [policy tests](../../scripts/ci/tests/test_policy.py). CI runs hooks against all tracked files. |
| Frontend | [Runner](../../scripts/ci/frontend.sh): ESLint, Node unit tests, Vite build, and Chromium/MSW tests. The workflow also builds a production frontend image with mock mode disabled. |
| Backend | [Runner](../../scripts/run_ms4_backend_tests.sh): module API, distributed inference, Austin HTTP, BFF tests, and combined coverage. The workflow also runs serving-code lint and offline monitoring regressions. |
| Application | [Compose runner](../../tests/ms4/run_compose_test.sh): browser-to-BFF-to-Gateway workflow with fixture identity, memory storage, and deterministic workers. |
| Austin | [Runner](../../scripts/ci/austin-model.sh): tests in [preprocessing](../../src/data-processor/austin_los/tests), [training](../../src/model-training/austin_los/tests), [deployment](../../src/model-deploy/austin_los/tests), and [workflow](../../src/ml-workflow/austin_los/tests). Uses the locked [CI dependency group](../../src/model-training/austin_los/pyproject.toml). |
| Breed | [Runner](../../scripts/ci/breed-model.sh): builds the existing [CPU test image](../../containers/e2e/breed.Dockerfile), then runs [Breed tests](../../src/model-training/breed_identification/tests) without network access. |
| Pawpularity components | [Runner](../../scripts/ci/training.sh): builds preprocessing and training images and runs their existing guard tests without network access. |
| Runtime images | Builds Gateway, Breed, Pawpularity, and Austin images; [import checks](../../scripts/ci/runtime-import.sh) verify imports and non-root execution without weights. |
| Infrastructure | The workflow runs [offline topology tests](../../infrastructure/gcp/tests), shell syntax checks, and Compose validation, including Firebase configuration with placeholder values. It does not deploy resources. |

### Current regression coverage

The runners discover tests rather than maintain a fixed filename list. New BFF `test_*.py` files, including [suggestion rules](../../src/firebase-bff/tests/test_suggestion_rules.py), run automatically under backend coverage. These checks exercise suggestion decisions and their API behavior. The frontend command discovers `tests/*.test.mjs` and `tests/unit/*.test.mjs`; removed estimate-explanation tests are no longer part of the suite. Text assistance now covers description drafting, while the browser system test checks prediction display without the removed explanation action.

The [distributed tests](../../src/distributed-inference/tests) and [Pulumi topology test](../../infrastructure/gcp/tests/test_topology.py) now target Gateway plus three model workers. The application system stack adds BFF and frontend, for six containers. Historical Module API compatibility tests remain separate.

[Offline monitoring tests](../../ops/monitoring/test_configure.py) cover alert configuration, idempotency, notification-channel validation, and mocked Google Cloud CLI resolution, including the Windows executable path and a missing CLI. They run in the Linux backend job and write `reports/ci/backend/monitoring-tests.log`; they do not install alerts, send notifications, or prove execution on a Windows runner.

The infrastructure job also validates [the model-fetch Compose configuration](../../compose.models.yaml) with placeholder credentials. This parses configuration only: CI does not fetch real model weights or access the production buckets.

To reproduce the monitoring checks locally:

```sh
python3 -m unittest discover -s ops/monitoring -p 'test_*.py' -v
```

### Install local pre-commit hooks

From the repository root, with Node.js 24, Python 3.12, and uv available:

```sh
npm ci --prefix src/frontend-app/my-app
uv tool install pre-commit==4.3.0
pre-commit install --install-hooks
pre-commit run --all-files --show-diff-on-failure
```

Each contributor must install the hook in their own clone. Ensure the uv tool executable directory is on `PATH` if `pre-commit` is not found. The first run downloads the pinned hook environments. Subsequent commits check matching staged files automatically; CI repeats the checks across all tracked files.

The hooks check merge markers, selected YAML/JSON files, Python lint in serving/infrastructure/CI code, and shell syntax. Whitespace checks apply to CI scripts and hook configuration. Ruff formatting is checked only for Python files under `scripts/ci/`; it does not reformat all business code. Changes to frontend JavaScript, TypeScript, or JSON trigger the frontend ESLint command. Hooks do not run the full model or browser suites.

If a hook modifies a file, review the diff, stage the correction, and commit again. For a Ruff formatting failure in a CI script, format the reported file with the pinned version, review it, and rerun the hooks:

```sh
uvx ruff==0.14.10 format --config src/module-api/pyproject.toml scripts/ci/check_shell.py
pre-commit run --all-files --show-diff-on-failure
```

### Reproduce CI locally

Run the backend, frontend, and system commands above for those jobs. The model regression entry points are:

```sh
uv sync --locked --project src/model-training/austin_los --python 3.12 --group ci
bash scripts/ci/austin-model.sh

# Docker must be running for these component suites.
bash scripts/ci/breed-model.sh
bash scripts/ci/training.sh preprocessing
bash scripts/ci/training.sh photo-training
```

The Breed runner explicitly uses `linux/amd64`; ARM hosts need Docker emulation. These suites do not require cloud credentials or downloaded production weights. Austin tests that require unavailable real-data assets explicitly skip and retain the skip reasons in the test log.

To inspect a selection plan or test CI policy without launching the component suites:

```sh
python3 scripts/ci/impact.py --files src/frontend-app/my-app/src/services/api.ts
python3 scripts/ci/impact.py --full
PYTHONPATH=scripts/ci python3 -m unittest discover -s scripts/ci/tests -v
```

These first two commands write `reports/ci/plan.json`; they select jobs but do not execute them. The exact image and infrastructure commands are in the linked workflow.

### Run and inspect GitHub Actions

1. Commit and push a branch to trigger affected checks, or open a pull request.
2. In GitHub, open **Actions → M4 CI**, then select the run for the commit SHA under review.
3. For a full run on any branch, choose **Run workflow**, select that branch, and run it manually. This requires repository Actions permissions.
4. Read **Select affected checks** and the **M4 CI Gate** summary. A skipped job is acceptable only when it was not selected.
5. Open failed job logs and download the corresponding artifacts. Fix application assertions in the owning component; fix runner, dependency, or selection failures in the CI configuration.

Repository administrators can require **M4 CI Gate** in branch protection or a ruleset. The workflow supplies the check; committing its YAML does not enable repository protection automatically.

### Coverage, reports, and limits

Coverage.py measures combined backend line coverage across the legacy module API, distributed inference, Austin serving code, and Firebase BFF. The [backend runner](../../scripts/run_ms4_backend_tests.sh) enforces **50%** minimum combined coverage. This is not a per-component threshold or a model accuracy metric.

| Actions artifact | Local output | Evidence |
| --- | --- | --- |
| `ci-selection-plan` | `reports/ci/plan.json` | Selected jobs, matrices, changed paths, and selection reason. |
| `backend-reports` | `reports/ci/backend/` | Suite logs (including `monitoring-tests.log`), JUnit XML, `coverage.txt`, `coverage.xml`, and HTML coverage. |
| `react-reports` | `reports/ci/frontend/` | Lint, unit, build, image, and browser outputs. |
| `application-reports` | `build/ms4-browser/` and `reports/ci/application/` in CI | Compose logs, dashboard screenshot, and CI system-test log. |
| `austin-model-reports` | `reports/ci/austin-model/` | Pytest log, skip reasons, and JUnit XML. |
| `breed-model-reports` | `reports/ci/breed-model/` | Image build and regression logs. |
| `training-<component>-reports` | `reports/ci/training-<component>/` | Component image build and test logs. |
| `image-<target>-reports` | `reports/ci/images/` in each CI matrix job | Runtime import log; image build output remains in the Actions job log. |
| `infrastructure-reports` | `reports/ci/infrastructure/` | Offline topology test log; Compose output is in the job log. |

Report upload steps use `if: always()` so available diagnostics are collected after failures. An early setup/build failure may occur before a report or screenshot exists; use the Actions step log in that case. The Compose runner collects container logs and stops its test containers on exit.

A full CI pass validates the automated fixture-based suites, image construction, and offline checks. It does not certify production Firebase/GCS permissions, real checkpoint predictions, cloud deployment, or model quality. Standalone PetFinder training is excluded from this M4 workflow. See [real-service browser verification](frontend_testing.md#verify-with-firebase-gcs-and-the-released-models) for separate acceptance testing.

The [CI evidence index](../evidence/ms4/tests/ci-results.md) records the verified six-container run and its reports. For a new change, use the Actions run matching its exact SHA.

Monitoring evidence images (`ops/monitoring/evidence/*.png`, `*.jpg`, and `*.jpeg`, including subdirectories) do not select backend or application jobs on ordinary branch changes. Monitoring code and configuration still select both jobs. Policy checks and the final gate still run; full validation on `main`, `milestone4`, PRs targeting either branch, and manual runs remains unchanged. See [selection rules](../../scripts/ci/impact.py) and [policy regression tests](../../scripts/ci/tests/test_policy.py).
