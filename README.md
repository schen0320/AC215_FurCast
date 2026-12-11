# FurCast — Milestone 4: APIs & Frontend Implementation

Milestone 5: [CI/CD, coverage and deployment handoff](docs/M5_CICD.md).

FurCast helps animal shelter staff register animals at intake and see each animal's predicted adoption chances. Milestone 4 adds a staff web app and a backend-for-frontend (BFF) API, containerized together with the model services from Milestones 2 and 3.

Milestone 5: [GKE deployment runbook](docs/M5_DEPLOYMENT.md) · [requirements and verification status](docs/M5_CHECKLIST.md). The GKE configuration is prepared for local review; a live deployment has not yet been verified.

1. [Application components](#1-application-components)
2. [Setup instructions](#2-setup-instructions)
3. [Usage guidelines](#3-usage-guidelines)

---

## 1. Application components

```text
Browser ──> frontend (React + nginx, :3000) ──/api/v1──> firebase-bff (FastAPI, :9000)
                                                            ├──> Firebase Auth + Firestore
                                                            ├──> Cloud Storage (photos)
                                                            └──> gateway (:8080) ──> breed, pawpularity, austin
```

| Component | Source | Technology | Local URL |
|---|---|---|---|
| Frontend (staff web app) | [`src/frontend-app/my-app/`](src/frontend-app/my-app/) | React 19, TypeScript, Vite, Tailwind CSS; served by nginx | http://localhost:3000 |
| BFF API | [`src/firebase-bff/`](src/firebase-bff/) | FastAPI, Firebase Admin | http://localhost:9000/api/v1 |
| Inference Gateway + model services | [`src/distributed-inference/`](src/distributed-inference/) | FastAPI, one container per model (MS3) | http://localhost:8080 |
| Local runner | [`furcast`](furcast), `compose.inference.yaml`, `compose.firebase.yaml`, `compose.models.yaml` | Docker Compose | — |

The other folders under `src/` (`data-collector`, `data-processor`, `model-training`, `ml-workflow`, `module-api`, `model-deploy`) hold the MS2–MS3 data pipeline and model code that the serving containers reuse.

### 1.1 Frontend

A single-page web app where shelter staff register animals, see their predicted adoption chances, act on suggestions, and check how the models are doing.

![Dashboard connected to the BFF and model services](docs/evidence/ms4/frontend/dashboard.png)

| URL | Page |
|---|---|
| `/` | Landing page |
| `/login`, `/register`, `/invite` | Sign in (email and password, or Google), create a workspace, accept a teammate's invitation |
| `/dashboard` | Today's Priorities: animals in care with their predictions (or past animals), and a detail panel per animal |
| `/intake/new` | Register a new animal in five steps |
| `/animals/:animalId/edit` | Edit a saved animal (same five steps) |
| `/monitoring` | Model Monitoring: prediction status, distributions, model descriptions, staff feedback |
| `/shelter`, `/workspace` | Shelter profile; invite and remove staff |

Every value that comes from a model, a rule or a template carries a source badge, so staff can tell predictions apart from their own entries.

The app runs in one of two modes, chosen at build time:

- **Live mode:** requests go to the BFF. Staff sign in with Firebase, and data is stored in Firestore and Cloud Storage.
- **Mock mode:** Mock Service Worker answers every `/api/v1` request in the browser from seed data in `src/mocks/`. No backend or cloud account is needed, and data resets on page reload. A banner shows that mock mode is on.

### 1.2 BFF API

The BFF is the only service the browser calls. It exposes 34 operations under `/api/v1`, and it:

- **Authenticates staff:** it verifies the Firebase ID token on every request and resolves the caller's organization workspace.
- **Stores records:** intakes, drafts, animals, suggestions and the shelter profile go to Firestore. Photos go to a private Cloud Storage bucket and are served through signed links that expire within 10 minutes.
- **Runs the models:** it calls the Gateway for photo scores, breed candidates, and the 30-day adoption probability and remaining stay, then returns display-ready values with a source badge. When a model fails, that value becomes `model_error`; the request still succeeds. The Austin predictions are recomputed every day and after each profile edit, so they match the animal's current days in shelter.
- **Drafts descriptions:** it writes an adoption description from the confirmed intake fields. This uses Vertex AI when enabled and labeled templates otherwise ([details](docs/ms4/staff_text_assistance.md)).

Reference: [API contract](docs/ms4/backend_api_contract.md) and [OpenAPI specification](docs/ms4/openapi.yaml).

### 1.3 Model services

The Gateway routes requests to independently containerized models:

| Model | Used for |
|---|---|
| `breed` | Species and breed suggestions from the cover photo |
| `pawpularity` | Photo score for each photo |
| `austin` | 30-day adoption probability and expected remaining stay |

See [serving and artifact versions](docs/distributed-inference.md).

---

## 2. Setup instructions

### 2.1 Run the full stack

**Prerequisites**

- Docker and the Google Cloud CLI.
- A Google account with access to the team's GCP projects `ac215-508611` (model weights, the photo bucket `gs://ac215-furcast`, and billing for Firebase and Gemini calls) and `furcast-3ccfe` (Firebase Auth and Firestore data). On `ac215-508611` the account needs permission to use the project for billing (`serviceusage.services.use`, included in Editor and Owner). Ask a project owner to add your account.
- Sign in once per machine with that account:

  ```sh
  gcloud auth application-default login
  ```

**Start**, from the repository root:

```sh
./furcast up
```

This builds and starts the frontend, the BFF, the Gateway and the model services. No configuration file is needed. The first run downloads the released model weights into `.furcast-serving/` and generates a local photo-link signing key in `.furcast-local.env`, so it takes several minutes. Later runs reuse both.

| Service | URL |
|---|---|
| Staff app | **http://localhost:3000** |
| BFF API | **http://localhost:9000/api/v1** (the browser reaches it through http://localhost:3000/api/v1) |
| Inference Gateway | **http://localhost:8080** (interactive docs at `/docs`) |

| Command | Action |
|---|---|
| `./furcast up` | Build and start; run again after code changes |
| `./furcast ps` | Container status; the models show `healthy` after about a minute |
| `./furcast logs` | Follow the logs |
| `./furcast down` | Stop and remove the containers (weights and key are kept) |

`make up`, `make ps`, `make logs` and `make down` do the same.

**Troubleshooting**

- **Port already in use:** set `FRONTEND_PORT=3001` or `BFF_PORT=9001`.
- **`/api/v1/auth/session` returns 503:** your Google account lacks access to `furcast-3ccfe`, or lacks `serviceusage.services.use` on `ac215-508611`, which the BFF uses as its billing project. IAM changes can take a few minutes to apply.
- **Apple Silicon:** the model services run as `linux/amd64` under emulation, so they start more slowly.

### 2.2 Run without GCP access

Neither option below needs cloud credentials:

- **Frontend only, with built-in data (mock mode):**

  ```sh
  docker compose up --build frontend
  ```

  Open **http://localhost:3001** and sign in with any email and password. Stop it with `docker compose stop frontend`.
- **The full stack with deterministic fixture models:** `bash tests/ms4/run_compose_test.sh` runs the staff intake workflow end to end in a browser. It uses port 3000, so run `./furcast down` first.

### 2.3 Frontend development

Requires Node.js 24.

```sh
cd src/frontend-app/my-app
npm ci
npm run dev        # mock mode at http://localhost:5173, reloads on change
```

Settings are read at build time. To change them, copy [`.env.example`](src/frontend-app/my-app/.env.example) to `.env.local`:

| Variable | Default | Meaning |
|---|---|---|
| `VITE_USE_MOCK` | `true` in `npm run dev`, `false` in `npm run build` | Mock mode or live mode |
| `VITE_API_BASE_URL` | `/api/v1` | API prefix |
| `VITE_FIREBASE_API_KEY`, `_AUTH_DOMAIN`, `_PROJECT_ID`, `_APP_ID` | none | Firebase Web config (live mode only; public by design) |

### 2.4 Tests

Install the test dependencies listed in the [testing guide](docs/ms4/testing.md#run-the-tests-locally). Run these commands from the repository root.

```sh
npm --prefix src/frontend-app/my-app run lint
npm --prefix src/frontend-app/my-app run typecheck
npm --prefix src/frontend-app/my-app test
bash scripts/run_ms4_backend_tests.sh
```

The guide also covers the browser and six-container system tests. The [CI guide](docs/M4_CI_GUIDE.md) explains which checks [M4 CI](.github/workflows/m4-ci.yml) runs for each change and how to read a run; the [CI evidence](docs/evidence/ms4/tests/ci-results.md) records the results.

---

## 3. Usage guidelines

### 3.1 Staff web app

**Sign in.** Register at `/register` with an email and password or with Google, verify your email, and create your organization. The owner invites staff from `/workspace`; invited staff open the link and sign in with the invited email.

**Dashboard (`/dashboard`).** The table lists the animals in care with two predictions: the chance of adoption in the next 30 days and the expected remaining stay. Search by name or breed, filter by species and age group, or sort by name, days in shelter or either prediction. Click an animal to open its detail panel, which shows its photos, photo score, predictions and suggestions such as "Add a description". Mark a suggestion done or dismiss it, or add your own. **Put on hold** marks an animal that is still in care but not open for adoption: it is not counted as available and gets no suggestions until the hold is released. **Record outcome** records when and why the animal left the shelter (adopted, transferred, returned to owner, died, euthanized or other); it then moves to **Past animals**. **About these predictions** explains what the numbers mean.

**Register a new animal (`/intake/new`).** **Save Draft** keeps your progress if you leave the page.

1. **Upload Photos:** up to five JPEG or PNG photos, 8 MB each. Each photo gets a photo score, and the best one is marked **Suggested cover**. Click a photo to make it the cover. The breed model then runs on the cover.
2. **Basic Info:** species and breed are prefilled from the breed model's top candidates. Check or change them, then add the age, coat color and whether the animal is a mixed breed.
3. **Profile Details:** name, intake date, sex, intake type and condition, spay/neuter and vaccination status, compatibility with kids, dogs and cats, and notes. **Save & draft description** drafts an adoption profile.
4. **Description Draft:** review, edit or regenerate the draft, then approve it.
5. **Review & Publish:** check everything; each block has an **Edit** link. **Publish** creates the animal, computes its predictions and adds it to the dashboard.

**Edit an animal (Edit profile in the detail panel).** This opens the same five steps, prefilled. Photo additions and removals save immediately; if you remove the cover, the highest-scoring remaining photo becomes the cover. Everything else is saved with **Save changes** on the last step, **Review & Save**.

**Monitoring (`/monitoring`).** Shows how many predictions are up to date, how today's predictions are distributed, a plain-language description of each model, and how often staff changed the models' suggestions.

### 3.2 API

Check that the services are up (no token needed):

```sh
curl http://localhost:9000/api/v1/health   # BFF: {"status":"ok",...}
curl http://localhost:8080/api/ready       # Gateway: {"status":"ready","models":{...}}
```

All other BFF endpoints need a Firebase ID token for a signed-in, email-verified staff account; without one they return `401 UNAUTHORIZED`. To call them by hand, sign in to the app, copy the `Authorization: Bearer …` header from any `/api/v1` request in the browser's developer tools (Network tab), and send it:

```sh
TOKEN=...   # the part after "Bearer "
curl -H "Authorization: Bearer $TOKEN" http://localhost:9000/api/v1/auth/session
curl -H "Authorization: Bearer $TOKEN" "http://localhost:9000/api/v1/animals?sort=pAdoptNext30&order=desc&pageSize=5"
```

Every model value carries a `sourceInfo` object with the model name, training population and computation time; breed results also include the model version. To call the models directly with a photo or JSON input, use the Gateway's interactive docs at http://localhost:8080/docs.

**More documentation:** [CI guide](docs/M4_CI_GUIDE.md) · [application design](APPLICATION_DESIGN.md) · [API contract](docs/ms4/backend_api_contract.md) · [testing guide](docs/ms4/testing.md)

## Austin ML workflow (MS5, before GKE)

See the [Austin task and workflow guide](src/ml-workflow/austin_los/README.md) for task-owned collection, preprocessing, from-scratch training, frozen promotion batches, matched validation, and local/GCS version archives. The default pipeline CLI now compiles the five-stage MS5 DAG; the historical three-stage DAG requires `--legacy-v2`. No GKE deployment is performed.

Austin MS5 now supports an explicit real-data historical replay, with paired old/new
model scoring and no production promotion. See the [replay evidence](docs/evidence/ms5/austin/historical-replay-verification.json)
and [workflow instructions](src/ml-workflow/austin_los/README.md#2026-12-08-run-a-complete-historical-replay-now).
