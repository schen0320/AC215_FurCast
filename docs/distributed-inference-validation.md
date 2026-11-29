# Distributed inference validation

The feature uses `milestone3`/`ms4-FE` commit `a85b27f` as its base. See the [architecture and runbooks](distributed-inference.md) for file locations, API contracts, deployment and cleanup.

| Verification | Command or method | Result |
| --- | --- | --- |
| Gateway unit, adapters and TCP integration | `python -m unittest discover -s src/distributed-inference/tests -v` with the runbook's web environment and source paths | 11 passed |
| Existing MS3 module API | `PYTHONPATH=src/module-api src/module-api/.venv/bin/python -m unittest discover -s src/module-api/tests -v` | 15 passed |
| Offline Pulumi topology | `infrastructure/gcp/.venv/bin/python -m unittest discover -s infrastructure/gcp/tests -v` | 1 passed. Five private instances, Private Google Access, service-account firewall boundaries and per-model conditional reads |
| Lint and shell syntax | Ruff 0.14.10 and `bash -n` for each GCP script | Passed |
| Locked inference dependencies | `uv sync --locked` and separate runtime import checks | Gateway and all four runtime imports passed. Breed's original Linux lock exceeded available cache space with CUDA packages. The replacement CPU serving lock installed successfully |
| Compose schema | `docker-compose -f compose.inference.yaml config -q` | Passed with Compose v2.40.3 |
| Docker image builds | GitHub Actions five-target build and non-root import smoke | The first run exposed a Breed import failure because Torch expected a user record for UID 65532. The Dockerfile now creates that record and CI asserts it for every target. Local BuildKit was blocked by the executor's Unix socket restriction. See the branch's latest Actions run for image build results |
| Actual model artifacts | Authenticated restoration required. Anonymous exact Breed DVC directory object read attempted | GCS returned 403. Published checkpoints and fitted artifacts remain unverified in this environment |
| Live GCP preview | `pulumi preview --stack dev --config-file <temporary-preview-config> --diff --non-interactive` with stand-in digests, Pulumi 3.278.0 and GCP provider 9.37.5 | Provider stopped because Application Default Credentials were absent. No live resource diff was obtained |
| Live GCP changes | Resource and publishing operations require explicit approval | Zero cloud resources created. Zero artifact or image uploads. Zero IAM changes |

The TCP integration suite starts a Gateway and four independent backend processes. The tests verify multipart bytes reach the intended worker, Austin schema validation, two simultaneous model requests overlapping, 400/413/415/422 handling, 503 on disconnect, 504 on a delayed model, correlation IDs in both processes, and recovery after restarting just one worker. One failed model degrades aggregate readiness while another continues to serve requests. These processes ran on a single local host, so the live multi-VM network and IAM still need an authenticated pilot.

Breed, Pawpularity, and Adoption Speed also executed their production adapters locally using generated fixture artifacts. Pawpularity and Adoption Speed matched their baseline CLI outputs on those inputs. The published model weights were unavailable for these checks.

## Local transport measurements

Medians from five sequential HTTP requests per backend on localhost using deterministic fixtures. Startup is the measured loader duration. RSS is the observed worker process memory after the requests. Pawpularity and Adoption Speed each have a deliberate 200 ms fixture delay. These values describe the test harness. Report real inference latency and memory separately once the published checkpoints are available.

| Backend | Client latency (ms) | Worker duration (ms) | Fixture load (ms) | RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Breed | 5.28 | 0.42 | 30.84 | 44.1 |
| Pawpularity | 210.76 | 201.24 | 17.97 | 44.0 |
| Adoption Speed | 206.53 | 200.96 | 17.75 | 42.9 |
| Austin | 9.19 | 0.73 | 14.98 | 43.1 |

The Gateway process used 47.9 MiB RSS during this sample.

## Milestone 4 readiness

- **Application design and code organization.** The feature isolates the gateway and four model processes, keeps production contracts at the HTTP boundary, and reuses existing model logic.
- **API and user-facing workflow.** All four endpoints have TCP contract coverage. The existing Breed page is wired to the Gateway and covered through its HTML request contract and multipart network tests. All models can be invoked through OpenAPI or the smoke script. Browser-based real-weight inference and a unified multi-model frontend remain pending.
- **Continuous integration.** PR and push workflow covers lint, test suites, Compose validation and per-target Docker builds. Cloud deployment is gated independently.
- **Demo and cloud.** Run the smoke script with the restored artifacts, collect real model timings, and capture the working UI. Then use the approved development stack and review a live preview with real image digests before any infrastructure changes.
