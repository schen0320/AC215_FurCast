# M5 CI Guide

FurCast's M5 CI checks the frontend, backend, model components, container images, and application integration. It selects checks from changed paths and combines their results in a single gate. CI does not deploy the application or replace acceptance testing with real cloud services and released model weights.

## Workflow and check selection

[`.github/workflows/m4-ci.yml`](../.github/workflows/m4-ci.yml) runs on pushes, pull requests, merge queues, and manual dispatch. The other workflow files are manual compatibility entry points that call the same workflow.

[`scripts/ci/impact.py`](../scripts/ci/impact.py) writes the selection plan to `reports/ci/plan.json`. The workflow uploads it as `ci-selection-plan` and displays it in the run summary.

| Changed area | Selected checks |
| --- | --- |
| React app | Frontend and application integration |
| Module API | Backend, all runtime images, and application integration; dependency manifests also select frontend |
| Distributed inference | Backend, all runtime images, and application integration; changes confined to `breed-runtime/` select the Breed image and Breed regressions instead of all images |
| Firebase BFF, Firebase infrastructure, or `tests/ms4/` | Frontend, backend, infrastructure, and application integration |
| Austin processing, training, deployment, or workflow | Backend, Austin regressions, Austin image, and application integration |
| Breed pipeline | Backend, Breed regressions, Breed image, and application integration |
| Pawpularity pipeline | Backend, Pawpularity image, preprocessing and training component tests, and application integration |
| Shared data collectors or `src/common/` | Austin regressions and application integration |
| Monitoring | Backend, including offline monitoring configuration tests, and application integration |
| Other infrastructure | Offline infrastructure checks |
| `docs/ms4/` or `src/frontend-app/docs/` | Frontend, backend, and application integration |
| Other `docs/` files or README files | Always-run policy checks and gate only |
| Shared configuration, CI, or unmapped paths | Full suite |

The selection script is authoritative for path-specific exceptions, including the retired `adoption_prediction` pipeline and the Breed test image. Policy checks run on every invocation: they execute the configured pre-commit hooks across all files and test the selection and gate logic. A documentation-only change therefore still runs these hooks, including frontend lint.

A full run is selected for every pull request, pushes to `main`, `milestone4` or `milestone5`, manual runs, merge queues, and unavailable or unreliable diffs.

Inspect selection locally from the repository root:

```sh
python3 scripts/ci/impact.py --files src/firebase-bff/app.py
python3 scripts/ci/impact.py --files src/frontend-app/my-app/src/App.tsx
python3 scripts/ci/impact.py --full
PYTHONPATH=scripts/ci python3 -m unittest discover -s scripts/ci/tests -v
```

## What the checks cover

| Check | Coverage |
| --- | --- |
| Frontend | ESLint, unit tests, a mock-mode build, Chromium tests using Mock Service Worker (MSW), and a production image build with mocks disabled |
| Backend | Serving-code lint, shell syntax, offline monitoring regressions, distributed inference tests, Module API tests including HTTP tests, Austin deployment tests, and BFF tests |
| Application | Browser workflow through React/nginx, the BFF, Gateway, and fixture model containers |
| Infrastructure | Pulumi topology tests without deployment, shell syntax, and application/model-fetch Compose configuration validation with placeholder credentials |
| Austin model | Pytest discovery across Austin data-processing, training, model-deployment, and ML-workflow tests; real-data checks can skip when DVC assets are absent |
| Breed model | A dedicated Docker test image running the Breed training test suite, with networking disabled during the test run |
| Runtime images | Build Gateway, Breed, Pawpularity, and Austin images as selected; check imports and non-root identity without model weights |
| Training components | Pawpularity preprocessing and photo-training component tests |

Backend and frontend runners discover test files rather than keep a fixed list: every BFF `test_*.py` file, including the suggestion-rule and description-drafting tests, runs under backend coverage. Distributed inference and infrastructure tests check the Gateway plus three model workers (Breed, Pawpularity, Austin). Read test counts from the current run rather than treating them as fixed requirements.

Offline monitoring regressions include mocked Windows CLI resolution and missing-CLI handling. Their output is archived as `reports/ci/backend/monitoring-tests.log`. These tests run on Linux and do not provision alerts or verify real notification delivery. Infrastructure checks also parse `compose.models.yaml` without downloading weights or using real credentials.

The application suite checks rejection of unauthenticated animal-list requests, browser login, photo upload and scoring, breed suggestions, publishing, saved details, photo bytes, and prediction displays. Browser service workers are blocked, so business requests pass through nginx, BFF, and Gateway.

Identity responses, storage, and model inference are test substitutes: the BFF uses an in-memory store and models return deterministic predictions. Passing this suite does not establish that real Firebase authentication, Firestore/GCS permissions, or released weights work. See the [testing guide](ms4/testing.md) and [frontend testing guide](ms4/frontend_testing.md) for additional testing workflows.

## Run checks locally

Use Node.js 24 (as specified in the frontend `.nvmrc`), Python 3.12, uv, and Docker with Compose. Run these commands from the repository root:

```sh
npm ci --prefix src/frontend-app/my-app
uv sync --locked --project src/module-api --python 3.12 --group browser
uv sync --locked --project src/model-training/austin_los --python 3.12 --group ci
uv sync --locked --project src/firebase-bff --python 3.12
uv run --locked --project src/module-api --group browser playwright install chromium

bash scripts/ci/frontend.sh
bash scripts/run_ms4_backend_tests.sh
bash scripts/ci/austin-model.sh
bash scripts/ci/breed-model.sh
PATH="$PWD/src/module-api/.venv/bin:$PATH" bash tests/ms4/run_compose_test.sh
```

Linux CI installs Chromium with `--with-deps`. On macOS, LightGBM may require the OpenMP runtime (`libomp`). The Compose application test uses port 3000 by default; set `FURCAST_MS4_TEST_PORT=13000` if it is occupied. The runner collects Compose logs and removes its test containers on exit.

Additional entry points:

```sh
# Offline infrastructure tests
uv sync --locked --project infrastructure/gcp --python 3.12
infrastructure/gcp/.venv/bin/python -m unittest discover -s infrastructure/gcp/tests -v

# Offline monitoring tests
python3 -m unittest discover -s ops/monitoring -p 'test_*.py' -v

# Pawpularity component checks (Docker required)
bash scripts/ci/training.sh preprocessing
bash scripts/ci/training.sh photo-training
```

These commands run the named suites; the workflow also performs image builds, lint, and configuration checks. Consult the workflow for the complete job steps. For running the real application, use the [README setup instructions](../README.md#2-setup-instructions).

## Coverage and reports

The backend runner combines coverage for distributed inference, Module API, all model-deploy modules, Austin serving code, and Firebase BFF. The configured minimum is **70% total line coverage**, defined in [`coverage.ini`](../src/distributed-inference/coverage.ini). The backend artifact includes `coverage.json` and a generated `test-gaps.md` inventory of untested/partially tested functions for the tested commit. See [M5 CI/CD](M5_CICD.md) for container tests and the GKE handoff. This is code coverage, not model accuracy.

| Location | Contents |
| --- | --- |
| `reports/ci/plan.json` | Selected jobs and selection reasons |
| `reports/ci/backend/` | Backend test logs, Module API JUnit results, and coverage XML, HTML, and text |
| `reports/ci/module-api/http-server.log` | Module API HTTP server log |
| `reports/ci/frontend/` | Frontend lint, unit, build, and browser reports |
| `reports/ci/application/tests.log` | Compose application job output captured by CI |
| `build/ms4-browser/` | Compose logs and the application prediction screenshot |
| Other subdirectories of `reports/ci/` | Model, infrastructure, runtime-image, and training reports |

Test-report upload steps use `if: always()` so reports are collected after failures when files are available. The frontend, backend, and application artifacts have a 14-day retention period. Test scripts use `pipefail` so piping output through `tee` does not hide failures.

## Read a CI result

1. Open the GitHub Actions run and inspect **Select affected checks** or the `ci-selection-plan` artifact.
2. Inspect failed jobs and download their report artifacts. For application failures, use `application-reports` for the browser screenshot and Compose logs.
3. Check **M5 CI Gate**. Selection and policy must succeed, and every selected job must succeed. Only unselected jobs may be skipped; failed or cancelled jobs are rejected.
4. Verify the successful run belongs to the exact commit being reviewed or delivered.

Repository administrators should require **M5 CI Gate** in branch protection. This is a recommendation, not confirmation that protection is configured. The gate validates the planned automated checks; real cloud and model acceptance remains separate.

Monitoring evidence images (`ops/monitoring/evidence/*.png`, `*.jpg`, and `*.jpeg`, including subdirectories) do not select backend or application jobs on ordinary branch changes. Monitoring code and configuration still select both jobs. Policy checks and the final gate still run; full validation on `main`, `milestone4`, PRs targeting either branch, and manual runs remains unchanged. See [selection rules](../scripts/ci/impact.py) and [policy regression tests](../scripts/ci/tests/test_policy.py).
