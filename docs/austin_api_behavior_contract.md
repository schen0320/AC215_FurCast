# Austin Model API Behavior and Output Contract

Recorded: November 11, 2026. Source scope: the current working tree on `milestone3-runcloud`.

## 1. Deliverable and verification status

The Austin API exposes predictions from the trained M1 cause-specific Cox competing-risks model over HTTP. Clients can request the probability of adoption in the next 30 days, median remaining shelter stay, or both outputs together.

| Requirement | Implementation and evidence |
| --- | --- |
| A functional API exposing model predictions | `server.py` loads M1 and its fitted preprocessor and calls `predict_animals`. Historical HTTPS evidence verifies real-model inference through `/predict`. |
| Documented endpoints, input/output formats, and examples | Sections 3–7 describe the HTTP contract and executable requests. |
| Unit or integration tests | Sections 9–11 document the individual tests, expected results, commands, and recorded execution result. |

**Release boundary:** `/predict/adoption` and `/predict/remaining-stay` are implemented and tested locally in the current source. They have not been deployed as part of this work. Historical Cloud Run evidence covers `/health` and `/predict` only. This document does not establish that the new routes are available on the deployed service or that the service is currently running.

## 2. Prediction lifecycle

At startup, the service loads `M1.joblib` and `train_fitted_preprocessor.joblib`. Locally, callers can supply both file paths through environment variables. On Cloud Run, the attached service account reads objects from GCS using Git-tracked DVC pointers; downloaded files are checked against their MD5 hashes. A sample prediction must succeed before the server listens on `0.0.0.0:$PORT` (default: 8080). Loading or startup prediction failures prevent the HTTP server from starting.

The request path is:

```text
JSON request → PredictionInput validation → fitted preprocessing
             → M1 competing-risk curves → conditional output calculation
             → endpoint-specific field selection → JSON response
```

Internally, `m_adopt` models adoption risk and `m_other` models other-exit risk. Both public outputs are derived from their combined curves. The two separate endpoints use the same prediction pipeline, rather than loading a different model for each output. Use `/predict` when both outputs are needed to avoid duplicate inference.

## 3. HTTP endpoints

Local base URL: `http://localhost:8080`.

Historically verified Cloud Run base URL: `https://furcast-austin-los-kfdpaun62a-uc.a.run.app`.

| Method | Path | Successful response | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | `200`, `{"status":"ready"}` | Startup readiness after model loading and the sample prediction succeed |
| POST | `/predict/adoption` | `200`, identifiers, `horizon_days`, `p_adopt_next30` | Adoption probability only |
| POST | `/predict/remaining-stay` | `200`, identifiers, `remaining_stay` | Remaining stay only |
| POST | `/predict` | `200`, complete `PredictionOutput` | Both outputs; preserves the existing interface |

All prediction endpoints accept one JSON object, not an array or HTTP batch. They require `Content-Type: application/json` and a valid `Content-Length`. The request body limit is 65,536 bytes (64 KiB); the request socket read timeout is 15 seconds. JSON responses include `Content-Type: application/json; charset=utf-8` and `Content-Length`. Successful prediction output contains no NaN or Infinity.

Cloud Run authentication is enforced by platform IAM: callers need Cloud Run Invoker and a valid identity token. The local adapter does not implement its own authentication layer. `/health` reports startup readiness; it does not reload the model or check GCS on every request.

## 4. Input contract

Each request represents an intake episode that is still in the shelter at prediction time. The caller must establish that the animal is currently in the shelter; the API does not infer this status.

Every field below is required. For nullable fields, send explicit JSON `null` instead of omitting the field. Additional fields are rejected. Use the dataset's normalized categorical vocabulary and the saved preprocessor; the string schema itself does not enumerate all category values.

| Field | JSON type | Meaning and constraints |
| --- | --- | --- |
| `episode_id` | string | Nonempty intake-episode identifier; not a model feature |
| `species` | string / null | Species at intake |
| `intake_type` | string / null | Intake category |
| `intake_condition` | string / null | Condition at intake |
| `sex_at_intake` | string / null | Sex/alteration category at intake |
| `breed_at_intake` | string / null | Breed at intake |
| `color_at_intake` | string / null | Color at intake |
| `age_days_approx` | number / null | Approximate age at intake in days; finite and nonnegative |
| `intake_month` | integer | 1–12; strings, floats, and booleans are rejected |
| `days_in_shelter` | integer | Whole elapsed days `d`, from 0 through 60; strings, floats, and booleans are rejected |

Clients should send the JSON types shown above. The age field uses Pydantic's default numeric coercion, while the two integer fields explicitly use strict validation.

The eight intake attributes are used for preprocessing. `episode_id` is excluded from modeling; `days_in_shelter` selects the conditional prediction landmark. Inference does not refit preprocessing and does not require outcome labels.

Complete request example (synthetic input, not a real animal record):

```json
{
  "episode_id": "furcast-cloud-run-smoke",
  "species": "Dog",
  "intake_type": "Stray",
  "intake_condition": null,
  "sex_at_intake": "Male",
  "breed_at_intake": "American Pit Bull Terrier",
  "color_at_intake": "White",
  "age_days_approx": 730,
  "intake_month": 3,
  "days_in_shelter": 14
}
```

This input is available in [sample_request.json](../src/deploy/cloud-run/austin/sample_request.json).

## 5. Successful output contract

### 5.1 Adoption probability: `POST /predict/adoption`

```json
{
  "episode_id": "furcast-cloud-run-smoke",
  "days_in_shelter": 14,
  "horizon_days": 30,
  "p_adopt_next30": 0.23708243262201018
}
```

`p_adopt_next30` is the probability of adoption during `(d, d+30]`, conditional on still being in the shelter at day `d`. Its range is `[0,1]`; it is not expressed as a percentage. `horizon_days` is always 30. This is not the probability of eventual adoption.

Let `F_adopt(t)` and `F_other(t)` be the cumulative incidence of adoption and other exits, and `S(t)=1-F_adopt(t)-F_other(t)`. Then:

```text
p_adopt_next30 = [F_adopt(d+30) - F_adopt(d)] / S(d)
```

This route does not return `remaining_stay`.

### 5.2 Remaining stay: `POST /predict/remaining-stay`

```json
{
  "episode_id": "furcast-cloud-run-smoke",
  "days_in_shelter": 14,
  "remaining_stay": {
    "statistic": "median",
    "endpoint": "any_exit",
    "estimated_days": 47,
    "exceeds_prediction_window": false,
    "lower_bound_days": null
  }
}
```

| Field | Behavior |
| --- | --- |
| `statistic` | Always `median`, not the mean |
| `endpoint` | Always `any_exit`: adoption or any other exit event; this field is not an API URL |
| `estimated_days` | First nonnegative whole remaining day at which conditional survival reaches 0.5 or below; not total LOS or time specifically to adoption |
| `exceeds_prediction_window` | Whether the median is beyond the intake-day-90 prediction grid |
| `lower_bound_days` | `90-d` when the median is beyond the grid; otherwise null |

The mutually exclusive beyond-window representation is illustrated below for a prediction at day 14:

```json
{
  "episode_id": "furcast-cloud-run-smoke",
  "days_in_shelter": 14,
  "remaining_stay": {
    "statistic": "median",
    "endpoint": "any_exit",
    "estimated_days": null,
    "exceeds_prediction_window": true,
    "lower_bound_days": 76
  }
}
```

Display this as `76+ days`, not an exact estimate of 76 days. It remains a successful `200` response. This route returns neither `p_adopt_next30` nor `horizon_days`.

### 5.3 Combined response: `POST /predict`

```json
{
  "episode_id": "furcast-cloud-run-smoke",
  "days_in_shelter": 14,
  "horizon_days": 30,
  "p_adopt_next30": 0.23708243262201018,
  "remaining_stay": {
    "statistic": "median",
    "endpoint": "any_exit",
    "estimated_days": 47,
    "exceeds_prediction_window": false,
    "lower_bound_days": null
  }
}
```

For identical inputs and model artifacts, fields returned by the separate routes must match the corresponding fields in the combined response.

The probability of approximately 23.708% and median of 47 days come from historical real-model verification. The separate response examples apply the current field-selection rules to that result; they are not evidence of deployed split-route verification. The beyond-window example illustrates the contract only.

## 6. Errors and status codes

| HTTP status | Trigger | Response behavior |
| --- | --- | --- |
| 400 | Invalid JSON or invalid Content-Length | `{"error":"invalid JSON or Content-Length"}` |
| 400 | Top-level JSON is not an object, or body length is nonpositive | `{"error":"expected a JSON object"}` |
| 400 | Fewer bytes received than declared | `{"error":"incomplete request body"}` |
| 408 | Request body read times out | `{"error":"request body timed out"}` |
| 411 | Content-Length missing | `{"error":"Content-Length required"}` |
| 413 | Request body exceeds 64 KiB | `{"error":"request too large"}` |
| 415 | Content-Type is not application/json | `{"error":"Content-Type must be application/json"}` |
| 422 | Missing, extra, incorrectly typed, or out-of-range fields | `error` and `fields`; supplied values are not echoed |
| 500 | Inference/output conversion fails, including negligible conditional survival | `{"error":"prediction failed"}`; internal exception details are hidden |
| 404 | Unknown GET/POST path, or GET on a prediction route | `{"error":"not found"}` |

Example 422 response:

```json
{
  "error": "invalid prediction input",
  "fields": ["days_in_shelter"]
}
```

Validation order is route → Content-Type → Content-Length/JSON body → schema → inference. If multiple issues exist, the earlier stage determines the response. Unimplemented methods such as `PUT` receive the Python HTTP server's 501 response, which can be HTML rather than the JSON format above. Cloud Run IAM's 403 responses are platform responses and are also outside the adapter's JSON contract.

Inference errors must not be presented as probability zero. A successful adoption probability cannot be null. Days above 60 are rejected rather than clipped or extrapolated. Missing categorical values or age must be explicit nulls.

## 7. Example requests

Run from the repository root after starting the local service as described in Section 8:

```bash
base_url=http://localhost:8080
curl -i "$base_url/health"

curl -sS "$base_url/predict/adoption" \
  -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json

curl -sS "$base_url/predict/remaining-stay" \
  -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json

curl -sS "$base_url/predict" \
  -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json

# Expected: 422; inference is not called.
curl -i "$base_url/predict/adoption" \
  -H 'Content-Type: application/json' --data '{}'

# Expected: 400.
curl -i "$base_url/predict/remaining-stay" \
  -H 'Content-Type: application/json' --data '{'
```

Authenticated request to the historically deployed `/predict` endpoint (the Google identity must have Invoker permission):

```bash
cloud_url=https://furcast-austin-los-kfdpaun62a-uc.a.run.app
curl -sS "$cloud_url/predict" \
  -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
  -H 'Content-Type: application/json' \
  --data-binary @src/deploy/cloud-run/austin/sample_request.json
```

The new split routes must be deployed before using their paths against the cloud URL.

## 8. Start the real-model API locally

Requirements: Python 3.12, uv, and GCS/DVC access to restore the model artifacts.

```bash
uv sync --locked --project src/model-training/austin_los
uv run --locked --project src/model-training/austin_los dvc pull \
  results/austin_los/product_v1.dvc \
  results/austin_los/austin_current_competing.dvc

export AUSTIN_MODEL_PATH="$PWD/results/austin_los/product_v1/models/M1.joblib"
export AUSTIN_PREPROCESSOR_PATH="$PWD/results/austin_los/austin_current_competing/train_fitted_preprocessor.joblib"
export PORT=8080
uv run --locked --project src/model-training/austin_los \
  python src/deploy/cloud-run/austin/server.py
```

Both local artifact paths must be set together. A successful startup log includes `sample_prediction=passed`, after which `/health` returns ready. If artifacts are missing/incompatible or the startup prediction fails, inspect startup logs; a health response will not be available. The process binds to all network interfaces, so network access restrictions belong to the runtime environment.

## 9. Unit tests

Source: [test_endpoint_unit.py](../src/deploy/cloud-run/austin/test_endpoint_unit.py), class `EndpointUnitTest`.

These tests instantiate the HTTP handler without a listening socket. A byte buffer supplies the request body, headers are constructed in memory, `send_json` is observed with a mock, and inference is replaced by a mock returning a valid `PredictionOutput`. This isolates routing, validation, field selection, and exception handling from networking and trained artifacts.

The successful mock prediction uses probability `0.25` and median remaining stay `47` days. These are fixture values, not measured model predictions.

| Test method | Endpoint(s) | Input/setup | Required assertions |
| --- | --- | --- | --- |
| `test_adoption_contract_and_validated_input` | `/predict/adoption` | Complete sample JSON; successful mock prediction | HTTP 200; exactly `episode_id`, `days_in_shelter=14`, `horizon_days=30`, `p_adopt_next30=0.25`; inference called exactly once with a validated `PredictionInput` |
| `test_remaining_stay_contract` | `/predict/remaining-stay` | Complete sample JSON; successful mock prediction | HTTP 200; exact response containing identifiers and `remaining_stay`; median 47, `any_exit`, no lower bound; inference called exactly once |
| `test_both_endpoints_reject_invalid_input_without_inference` | Both split routes | `days_in_shelter=61` | HTTP 422; `fields=["days_in_shelter"]`; inference never called |
| `test_both_endpoints_hide_inference_errors` | Both split routes | Inference raises `RuntimeError` containing a private path | HTTP 500 with only `{"error":"prediction failed"}`; internal details are not exposed |

Run unit tests from the repository root:

```bash
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin \
  -p 'test_endpoint_unit.py' -v
```

Expected summary:

```text
Ran 4 tests
OK
```

## 10. Integration tests

Source: [test_endpoint_integration.py](../src/deploy/cloud-run/austin/test_endpoint_integration.py), class `EndpointIntegrationTest`.

Each test starts a real `ThreadingHTTPServer` on an available localhost port and sends requests through `HTTPConnection`. The integrated path includes HTTP request parsing, Pydantic validation, the production `prediction_outputs` and conditional-curve calculations, field selection, and JSON response serialization. Responses must declare `application/json; charset=utf-8`. Connections and the server are cleaned up after each test.

### Analytical curve fixture

The fixture replaces learned model curves with deterministic cumulative-incidence arrays over days 0–90:

```text
F_adopt(t) = 0.006 × t
F_other(t) = 0.004 × t
S(t)       = 1 - 0.01 × t
```

At prediction day 14, `S(14)=0.86`. The next-30-day adoption increment is `0.18`, so the expected conditional probability is `0.18/0.86 ≈ 0.2093023`. Conditional survival first reaches 0.5 at intake day 57, giving a median remaining stay of `57-14=43` days. A second fixture scales both incidence curves by 0.1; the median is then beyond day 90, giving a remaining-stay lower bound of 76 days.

| Test method | Endpoint(s) | Input/setup | Required assertions |
| --- | --- | --- | --- |
| `test_adoption_conditional_probability_over_http` | `/predict/adoption` | Sample JSON at day 14; analytical curves | HTTP 200; exact public field set; matching episode ID; day 14 and horizon 30; probability approximately `0.18/0.86`; validated record preserves the supplied input |
| `test_remaining_stay_conditional_median_over_http` | `/predict/remaining-stay` | Sample JSON at day 14; analytical curves | HTTP 200; exact response; median 43 days, `any_exit`, `exceeds_prediction_window=false`, lower bound null |
| `test_remaining_stay_beyond_window_over_http` | `/predict/remaining-stay` | Incidence curves multiplied by 0.1 | HTTP 200; estimate null, `exceeds_prediction_window=true`, lower bound 76 days |
| `test_both_routes_validate_inputs_before_curve_calculation` | Both split routes | Negative elapsed days, month 13, or an extra field | HTTP 422 for each route/case; correct offending field; curve calculation never called |
| `test_split_outputs_match_combined_endpoint_at_window_boundaries` | All prediction routes | Valid requests at days 0 and 60 | HTTP 200; each split response equals the matching fields from `/predict` |

Run integration tests:

```bash
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin \
  -p 'test_endpoint_integration.py' -v
```

Expected summary:

```text
Ran 5 tests
OK
```

These fixtures validate calculations and API behavior. Their probability and remaining-stay values must not be confused with the historical real-model sample output of approximately 23.708% and 47 days.

## 11. Regression coverage and recorded results

Additional source: [test_cloud_run.py](../src/deploy/cloud-run/austin/test_cloud_run.py). Despite the filename, these six tests run locally; they do not contact Cloud Run.

| Test method | Coverage |
| --- | --- |
| `test_health_and_prediction_use_the_repository_schema` | HTTP health response and combined prediction validated against `PredictionOutput` |
| `test_bad_inputs_are_rejected_before_inference` | Malformed JSON/non-object body → 400; wrong content type → 415; excessive body size → 413; invalid day → 422; no inference |
| `test_separate_endpoints_return_only_the_requested_output` | Both split responses match combined fields; empty objects receive 422 |
| `test_remaining_stay_preserves_beyond_window_lower_bound` | Split remaining-stay response preserves null estimate and lower bound |
| `test_internal_prediction_failure_returns_generic_error` | Combined endpoint returns generic 500 on inference failure |
| `test_fetches_only_the_named_object_and_checks_its_hash` | DVC loader selects the specified object and rejects corrupt file contents using mocked GCS objects |

Recorded execution on November 11, 2026:

| Suite | Test methods | Result |
| --- | ---: | --- |
| Isolated endpoint unit tests | 4 | Passed |
| HTTP + output-calculation integration tests | 5 | Passed |
| Existing API/DVC regression tests | 6 | Passed |
| **Total** | **15** | **All passed** |

Counts are unittest test methods; parameterized `subTest` cases exercise additional combinations within those methods.

Run the full suite:

```bash
uv run --locked --project src/model-training/austin_los \
  python -m unittest discover -s src/deploy/cloud-run/austin -v
```

Recorded summary from the latest execution for this document's evidence:

```text
Ran 15 tests in 0.270s
OK
```

Execution time will vary. The recorded run used Python 3.12 in a temporary dependency environment with package aliases pointing to current source, executing the same unittest discovery suite. It did not reinstall the complete locked Austin training environment. The result verifies API behavior and production curve-output conversion; it does not establish full training-lockfile installation or trained-model loading compatibility.

Coverage limitations: these tests do not use trained weights, access live GCS, deploy Cloud Run, verify IAM, evaluate model quality or load performance, or exercise every Content-Length and timeout branch. A complete release check should additionally restore trusted artifacts, run the real-model startup and sample requests, deploy the new image, and verify all routes using an authorized cloud caller. Those release checks are not claimed as completed here.

## 12. Historical real-model verification

The repository's [Cloud Run deployment verification](../src/deploy/cloud-run/austin/deployment-verification.md) records a November 8, 2026 verification of revision `furcast-austin-los-00001-759`, built from source commit `65e5a7db584c3184b97d1fe4bbbd9757a7c587ca`.

| Request | Historical observation |
| --- | --- |
| Authenticated GET /health | 200, ready |
| Authenticated POST /predict with the sample request | 200; probability approximately 0.237082432622; median remaining stay 47 days |
| Authenticated POST /predict with an empty object | 422 |
| GET /health without an identity token | 403 |

The recorded successful prediction log is timestamped `2026-11-08T18:04:13.693594Z` and reports approximately 20.7 ms latency. This single request does not characterize cold starts or the overall latency distribution. The online result matched the local container result at that verification. This work has not refreshed that live evidence.

## 13. Interpretation limits and source references

The 0–60-day input range ensures that the 30-day horizon falls within the intake-day-90 grid; it does not establish adequate empirical support at every landmark. Predictions are model estimates rather than promised exit dates. Remaining stay is measured until any exit event. Calibration and drift limitations are described in the [Austin model report](austin_los_P%28adopt%29_report.md).

Implementation references:

- [HTTP adapter](../src/deploy/cloud-run/austin/server.py)
- [Pydantic input/output schemas](../src/model-deploy/austin_los/prediction_schema.py)
- [Inference entry](../src/model-deploy/austin_los/scripts/predict_sample.py)
- [Public output conversion](../src/model-deploy/austin_los/product_outputs.py)
- [Conditional curve calculations](../src/model-training/austin_los/product_outputs.py)
- [Artifact loader](../src/deploy/cloud-run/austin/artifacts.py)
- [Model input/output guide](austin_model_input_output.md)
