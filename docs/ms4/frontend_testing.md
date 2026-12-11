# MS4 frontend and system tests

`M4 CI` runs ESLint, the Node unit suite, a Vite production build, the backend
suites and coverage, and Chromium browser tests. It selects relevant jobs on
development branches and runs the full set for pushes to `main` or `milestone4`,
pull requests targeting either branch, manual runs, and merge queues; see the
[CI guide](../M4_CI_GUIDE.md) for the selection rules. The workflow uploads the test logs, coverage
reports, and browser screenshots.

| Suite | Path exercised |
| --- | --- |
| Unit | Calendar rules, API query encoding, authenticated file uploads, and error mapping. |
| Browser with MSW | Mock sign-in, animal details, monitoring filters, dashboard error and recovery, and photo-score and breed results. |
| Browser with local Compose | Staff sign-in, protected API, intake upload, photo rating and breed inference requests, publishing, saved media retrieval, Austin results, and template-assisted intake descriptions. |

## Run the browser tests against local Compose

From the repository root with Docker Compose, uv, and Python 3.12:

```sh
uv sync --locked --project src/module-api --python 3.12 --group browser
uv run --locked --project src/module-api --group browser playwright install chromium
PATH="$PWD/src/module-api/.venv/bin:$PATH" bash tests/ms4/run_compose_test.sh
```

The script builds and launches the local stack at `http://127.0.0.1:3000`, waits
for the BFF and inference Gateway, runs Chromium, and collects the screenshot and
Compose logs under `build/ms4-browser/`. The `application-reports` CI artifact
contains the same files. Set `FURCAST_MS4_TEST_PORT` if the port is already in use.

[CI evidence](../evidence/ms4/tests/ci-results.md) links to the current run's screenshot and logs. The earlier repository screenshot also shows deterministic predictions after a browser published an intake.

The six-container stack runs the React bundle and nginx reverse proxy, the
Firebase BFF, the Gateway, and the Breed, Pawpularity, and Austin fixture workers. A test-only BFF entry point supplies
in-memory data and photo storage. Playwright supplies fixture responses only for
Firebase Identity Toolkit and Secure Token. Each Gateway worker uses deterministic
model output. Application API requests pass through nginx, the BFF, and the Gateway.
No cloud credentials or model downloads are needed for this test.

## Run the frontend unit and browser mock tests

With Node 24 and the Playwright installation above, run from the repository root:

```sh
npm ci --prefix src/frontend-app/my-app
bash scripts/ci/frontend.sh
```

The script starts the preview server, runs the MSW browser suite, and saves the
logs and screenshots under `reports/ci/frontend/`.

## Verify with Firebase, GCS, and the released models

Use an approved test project and a verified staff user because this browser
check publishes an intake. Follow the [full-stack setup](../../README.md#21-run-the-full-stack) to set up Google credentials and start the released models
with `./furcast up` from the repository root. Install Chromium with the same
Playwright command listed above. Set `FURCAST_E2E_EMAIL` and
`FURCAST_E2E_PASSWORD` in the terminal environment. Set `FURCAST_FRONTEND_URL`
if using a frontend port other than 3000.

```sh
FURCAST_E2E_REAL_MODELS=1 FURCAST_E2E_SCREENSHOT=build/ms4-browser/real-models.png \
  PYTHONPATH=tests/ms4 src/module-api/.venv/bin/python -m unittest discover \
  -s src/frontend-app/my-app/tests/browser -p test_live_browser.py -v
```

In this mode Chromium uses Firebase sign-in and checks the actual predictions
and photo returned by the team services.
