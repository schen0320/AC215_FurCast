# MS4 backend tests

Use Python 3.12 and run from the repository root:

```sh
uv sync --locked --project src/module-api
uv sync --locked --project src/model-training/austin_los
uv sync --locked --project src/firebase-bff
uv pip install --python src/firebase-bff/.venv/bin/python --index-url https://pypi.org/simple --no-deps coverage==7.10.6
bash scripts/run_ms4_backend_tests.sh
```

| Level | Checks |
| --- | --- |
| Unit | Serving schemas, invalid inputs, model adapter arguments, response routing and artifact checks. |
| Integration | Austin response calculations, FastAPI requests, staff auth and access checks, photo upload and storage, publishing, and model gateway responses. |
| System | Real TCP requests through the distributed gateway and four fixture workers, including worker recovery, timeouts and readiness. |

The runner uses pytest and Python's `unittest`. Coverage.py combines line
coverage for the gateway, serving adapters, module API, Austin HTTP and
inference code, and Firebase BFF. The runner fails below 50% line coverage and
writes `coverage.txt`, `coverage.xml`, and `html/index.html` in
`reports/ci/backend/`. GitHub Actions uploads them in the `backend-reports` artifact
along with suite logs and the module API's JUnit XML. Test data and model fixture
outputs are deterministic and require no GCP credentials.

See [frontend and system tests](ms4/frontend_testing.md) for the browser check
that exercises the Firebase BFF and inference Gateway over local Compose.
