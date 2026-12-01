# MS4 frontend and system tests

`MS4 frontend tests` runs ESLint, the Node unit suite, a Vite production build,
and Chromium browser tests on pushes and pull requests. `Distributed inference`
runs the backend suites and publishes their combined coverage report.

| Suite | Path exercised |
| --- | --- |
| Unit | Calendar rules, API query encoding, authenticated file uploads, and error mapping. |
| Browser with MSW | Mock sign-in, animal details, monitoring filters, dashboard error and recovery, and photo-score and breed results. |
| Browser with local Compose | Staff sign-in, protected API, intake upload, photo rating and breed inference requests, publishing, saved media retrieval, Austin results, and the UI fallback after an inference timeout. |

## Run the browser tests against local Compose

From the repository root with Docker Compose and Python 3.12:

```sh
python -m pip install playwright==1.62.0
python -m playwright install chromium
bash tests/ms4/run_compose_test.sh
```

The script builds and launches the local stack at `http://127.0.0.1:3000`, waits
for the BFF and inference Gateway, runs Chromium, and collects the screenshot and
Compose logs under `build/ms4-browser/`. The `ms4-local-browser-evidence` CI artifact
contains the same files. Set `FURCAST_MS4_TEST_PORT` if the port is already in use.

[Chromium screenshot of the local staff intake result](../evidence/ms4/tests/dashboard-predictions.png).
The screenshot shows deterministic test predictions after the browser published an intake.
The timeout case makes the Austin fixture delay beyond the Gateway deadline. It
checks that staff can still publish and reopen the intake, that both Austin values
are null with status `model_error`, and that the detail panel shows **Model error**
for both predictions. The runner verifies Gateway HTTP 504 and uploads
`dashboard-prediction-timeout.png` alongside the success screenshot.

This stack runs the real React bundle, nginx reverse proxy, Firebase BFF HTTP
routes, and Gateway over local HTTP. A test-only BFF entry point supplies
in-memory data and photo storage. Playwright supplies fixture responses only for
Firebase Identity Toolkit and Secure Token. Each Gateway worker uses deterministic
model output. Application API requests pass through nginx, the BFF, and the Gateway.
No cloud credentials or model downloads are needed for this test.

## Run the frontend unit and browser mock tests

From `src/frontend-app/my-app` with Node 24 and the Playwright installation above:

```sh
npm ci
npm run lint
npm test
VITE_USE_MOCK=true VITE_API_BASE_URL=/api/v1 npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

From another terminal in the same directory:

```sh
python -m unittest discover -s tests/browser -p test_mock_browser.py -v
```

## Verify with Firebase, GCS, and the released models

Follow the [Firebase integration checklist](firebase-integration-checklist.md)
to configure a team-approved test project, a verified staff user, and staged
model artifacts. From the repository root, start the real stack with
`docker compose --env-file .env.firebase -f compose.inference.yaml -f compose.firebase.yaml up --build -d`.
Use a designated test project because this browser check publishes an intake.
Set `FURCAST_E2E_EMAIL` and `FURCAST_E2E_PASSWORD` in the terminal environment and run:

```sh
FURCAST_E2E_REAL_MODELS=1 FURCAST_E2E_SCREENSHOT=build/ms4-browser/real-models.png \
  PYTHONPATH=tests/ms4 python -m unittest discover \
  -s src/frontend-app/my-app/tests/browser -p test_live_browser.py -v
```

In this mode Chromium uses Firebase sign-in and checks the actual predictions
and photo returned by the team services.
