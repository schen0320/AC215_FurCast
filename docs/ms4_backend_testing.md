# MS4 backend tests

Use Python 3.12 and run from the repository root:

```sh
uv sync --locked --project src/module-api
uv sync --locked --project src/model-training/austin_los
uv sync --locked --project src/firebase-bff
uv pip install --python src/module-api/.venv/bin/python coverage==7.10.6
uv pip install --python src/model-training/austin_los/.venv/bin/python coverage==7.10.6
uv pip install --python src/firebase-bff/.venv/bin/python coverage==7.10.6
bash scripts/run_ms4_backend_tests.sh
```

| Level | Checks |
| --- | --- |
| Unit | Serving schemas, invalid inputs, model adapter arguments, response routing and artifact checks. |
| Integration | Austin response calculations, FastAPI requests, staff auth and access checks, photo upload and storage, publishing, and model gateway responses. |
| System | Real TCP requests through the distributed gateway and four fixture workers, including worker recovery, timeouts and readiness. |

Coverage combines the gateway and serving adapters, the existing module API, and
Austin's HTTP and inference code, and the Firebase BFF. The runner fails below 50% line coverage and
writes `build/coverage/ms4-backend/coverage.xml`. GitHub Actions uploads the
report. Test data and model fixture outputs are deterministic and require no GCP
credentials.

See [frontend and system tests](ms4/frontend_testing.md) for the browser check
that exercises the Firebase BFF and inference Gateway over local Compose.
