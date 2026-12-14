# Milestone 5 CI/CD

2026-12-14: the submission branch is **main**. Its release workflow runs reusable M5 CI before deploying the exact same commit. [Acceptance evidence](evidence/ms5/ci/README.md) · [model metrics and promotion limits](M5_ML_METRICS.md)

This change builds on `m5-gke-integration-local` at `11dbf4f` so the deployment
workflow uses the same release scripts and Kubernetes resources as the GKE work.
It does not create a cluster or change IAM.

## Pull requests and tests

Every pull request, including documentation-only PRs and PRs to feature branches,
runs the full M5 CI suite. Main pushes run the full suite inside the release workflow; pushes to
`milestone4` and `milestone5` also run the full suite. Ordinary branch pushes retain affected-path selection.
Require **M5 CI Gate** before merging; a repository administrator configures that
rule. The gate rejects failed, cancelled, missing, or unexpectedly skipped jobs.

| Active component | Automated tests | Execution |
| --- | --- | --- |
| Frontend | Node unit tests; Playwright UI tests | Host and frontend Docker build stage |
| Firebase BFF | API, authorization, workspace, photo, rules, text and backfill suites | Host for coverage; production image with mounted test files |
| Gateway | HTTP validation, forwarding, startup, artifact and adapter units | Host and Gateway image |
| Breed serving | Shared worker and Breed adapter units; Breed core/API regressions | Serving image plus existing CPU test image |
| Pawpularity serving | Shared worker and photo adapter units | Serving image |
| Austin serving | Shared worker, Austin adapter, schema and endpoint suites | Serving image and locked Austin environment |
| Data collector | Snapshot consistency/hash, no overwrite, v2 publication, failed collection | Collector image, with network disabled during tests |
| Austin processing/training/workflow | Existing synthetic data, training, deployment and pipeline regressions | Locked Austin CI environment |
| Breed processing/training/workflow | Existing Breed component suite | CPU test image |
| Pawpularity processing/training | Existing preprocessing and training guard suites | Each component image |

The serving-image tests mount test inputs read-only and import the code and
dependencies installed in the built image. Model constructors are substituted;
these are unit tests, not proof that released weights load. Image import/non-root
checks remain separate. Tests do not download production data or call GCP.
Historical PetFinder containers are not part of the active six-service deployment;
their retained API adapters remain in backend tests and coverage.

API integration runs on every PR through TestClient, real local TCP servers,
and the six-container browser workflow. The latter crosses React/nginx, BFF,
Gateway and worker HTTP boundaries, with fixture identity, memory storage and
deterministic workers. No passing fixture test implies real Firebase/GCS acceptance.

## Coverage and untested functions

Run from the repository root on Linux with Python 3.12 and uv:

```sh
uv sync --locked --project src/module-api --python 3.12
uv sync --locked --project src/firebase-bff --python 3.12
uv sync --locked --project src/model-training/austin_los --python 3.12 --group ci
bash scripts/run_ms4_backend_tests.sh
```

Both the combined backend configuration and standalone Module API configuration
enforce **70% line coverage**. The combined source includes BFF, Module API,
distributed serving, Austin Cloud Run serving, and **all `src/model-deploy/`
modules**, including files not imported by tests. Test files are excluded.
Frontend, notebooks and scientific training libraries are tested separately and
are not part of this serving-code percentage. Model accuracy is a separate metric.

The `backend-reports` Actions artifact contains:

- `coverage.txt`, `coverage.xml`, `coverage.json`, and HTML coverage.
- `test-gaps.md`: measured coverage per module and the qualified name and missing
  lines of every partially covered or untested function, tied to the tested SHA.
- Suite logs, including BFF/collector container tests and Module API HTTP logs.

The generated function list is the current inventory; older checked-in M4 reports
are historical. Known gaps requiring separate validation include real Firestore
transaction contention, GCS/IAM failures, Firebase sign-in, and loading released
model bundles. Low-level scientific model code outside the serving scope has
component tests but does not have a combined coverage claim. AST function ranges
can overlap for nested functions; consult the HTML report for exact execution.

## Automatic delivery after main updates

A push to `main` (normally a merged pull request) starts **M5 GKE application release**. The first job calls
`m5-ci.yml` from the same commit. The deployment job runs after the CI gate passes
and uses the push SHA for checkout, image builds and rollout. It checks the branch tip
before publishing and again before applying the release. Pull requests run the CI suite separately.
The release artifact `gke-release-<sha>` includes image digests, rollout and health logs,
and the URL of the run that executed CI.

The GKE owner must finish the existing bootstrap described in
[M5_DEPLOYMENT.md](M5_DEPLOYMENT.md), including cluster, namespace, runtime service
accounts, model objects, media Secret, Artifact Registry access and scoped CD RBAC.
The runner must be able to reach the Kubernetes API endpoint.

Then configure:

| Scope | Setting | Value |
| --- | --- | --- |
| Repository Actions variable | `ENABLE_GKE_DEPLOY` | `true`, after bootstrap is ready |
| `gke-demo` environment variable | `GKE_WIF_PROVIDER` | Workload Identity provider restricted to this repository/main (`github-main`) |
| `gke-demo` environment variable | `GKE_DEPLOY_SERVICE_ACCOUNT` | Existing deployment service account email |
| `gke-demo` environment variable | `VITE_FIREBASE_API_KEY` | Public Firebase Web configuration |
| `gke-demo` environment variable | `VITE_FIREBASE_APP_ID` | Public Firebase Web configuration |
| Tracked file | `config/gke-model-release.json` | Real released model manifest; use the example schema |

This workflow uses Workload Identity Federation; do not add a service-account key
to Git. The current deployment scripts target project `ac215-508611`, region
`us-central1`, cluster `furcast-demo`, namespace `furcast`, and registry `furcast215`.
Change them with the GKE owner if those resources change. Environments with required
reviewers intentionally pause delivery; omit that protection if fully automatic
delivery after merge is the chosen course setup.

## Acceptance evidence

1. PR run for the final SHA: M5 CI Gate succeeds; inspect test counts and skip reasons.
2. Backend report: coverage at least 70%; attach `test-gaps.md` to the submission.
3. Merge reviewed work into main and retain the resulting
   successful release workflow, digest manifest, rollout and public health logs.
4. Separately verify real login, upload, persistence and model output in a test
   workspace. The CD health check is read-only and does not prove those write paths.

Automatic main delivery passed in [run 49156589405](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589405) for `9e38bd6`: CI, six rollouts and public health succeeded. The later `63f12e6` run passed all 15 CI jobs but hit HTTP 503 immediately after rollout and restored the previous release. It is failure/recovery evidence, not a successful release.

`verify.sh` now uses a bounded public-health wait: at most 12 attempts, 5 seconds between attempts, 10 seconds per request. HTTP 200 and JSON `status=ok` remain mandatory. Persistent errors still fail and preserve rollback. Seven HTTP/connection regressions cover success, recovery, exhaustion and invalid responses. The final main revision must pass its own deployment.

## Updated Austin workflow integration

The test branch integrates milestone5's login correction and adoption_prediction's
Austin collection, training, release and storage changes. Austin deployment and
workflow tests now contribute to combined backend coverage; new release/storage
modules are not silently omitted. Collector unit tests import the owned
`austin_los` modules so mocks reach the implementation behind the compatibility CLIs.
The real/scheduled ML workflow remains unchanged and does not run on ms5-test pushes.
The old 73% result belongs to the earlier code; use the new CI artifact for this revision.

## Submission evidence and measured gaps

Main `63f12e62fc0259607b4ad39c067809f8440591df` passed all 15 CI jobs. Combined API/backend coverage was **2116/2941 = 71.95%**, exceeding the enforced 70%. Individual modules may be lower. [Evidence and measured function/module gaps](evidence/ms5/ci/README.md).

Fresh runs generate `backend-reports` with coverage JSON/XML/HTML and `test-gaps.md`. Keep the final run's reports for submission (14-day retention; release artifacts: 30 days). Earlier percentages are historical snapshots, not current measurements.

[M5_ML_METRICS.md](M5_ML_METRICS.md) documents Austin evaluation and promotion limits. Historical replay cannot authorize model deployment. Application CD does not relax the model quality gates.

## Updating a teammate's local checkout

Run `git status` first and save local edits by committing or using `git stash push -u`. Then run `git fetch origin`, `git switch main`, and `git pull --ff-only origin main`. If the histories diverged, save a backup branch and inspect the difference. `git reset --hard origin/main` discards tracked local edits; use it only after saving or intentionally discarding those edits.
