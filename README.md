# FurCast — Milestone 4: APIs & Frontend Implementation

FurCast helps animal shelter staff register animals at intake and see each animal's predicted adoption chances. Milestone 4 adds a staff web app, a backend-for-frontend (BFF) API, and the containers that run them together with the model services from Milestones 2 and 3.

| Part | Contents |
|---|---|
| [Part 1](#part-1--application-components) | Description of the application components |
| [Part 2](#part-2--setup-instructions) | Setup instructions |
| [Part 3](#part-3--usage-guidelines) | Usage guidelines |

---

## Milestone 4 materials

- [Application design and staff workflow](APPLICATION_DESIGN.md)
- [API contract](docs/ms4/backend_api_contract.md) and [OpenAPI](docs/ms4/openapi.yaml)
- [Milestone 4 test documentation](docs/ms4/testing.md) and [CI evidence](docs/evidence/ms4/tests/ci-results.md)
- [CI guide](docs/M4_CI_GUIDE_ZH.md) and [presentation](docs/ms4/FurCast_MS4_Presentation.pptx)

## Part 1 — Application components

```text
Browser ──> frontend (React + nginx, :3000) ──/api/v1──> firebase-bff (FastAPI, :9000)
                                                            ├──> Firebase Auth + Firestore
                                                            ├──> Cloud Storage (photos)
                                                            └──> gateway (:8080) ──> breed, pawpularity, adoption-speed, austin
```

### Repository layout

| Path | Contents |
|---|---|
| [`furcast`](furcast) | One-command local runner: `./furcast up` / `down` / `ps` / `logs` ([2.3](#23-full-stack-with-containers)) |
| [`src/frontend-app/my-app/`](src/frontend-app/my-app/) | Staff web app (React, TypeScript, Vite), served by nginx ([1.1](#11-frontend)) |
| [`src/firebase-bff/`](src/firebase-bff/) | BFF API (FastAPI) between the browser, Firebase and the models ([1.2](#12-bff-api)) |
| [`src/distributed-inference/`](src/distributed-inference/) | Gateway and the four model-serving containers ([1.3](#13-model-services)) |
| [`src/module-api/`](src/module-api/), [`src/model-deploy/`](src/model-deploy/) | Model prediction code reused by the serving containers (MS3) |
| [`src/data-collector/`](src/data-collector/), [`src/data-processor/`](src/data-processor/), [`src/model-training/`](src/model-training/), [`src/ml-workflow/`](src/ml-workflow/) | Data pipeline and model training (MS2–MS3) |
| `compose.inference.yaml`, `compose.firebase.yaml`, `compose.models.yaml` | Full application stack; `./furcast up` combines them |
| `compose.ms4-test.yaml` | Same stack with deterministic fixture models, for CI system tests |
| `compose.yaml`, `compose.photo.yaml` | MS2 data and training pipelines |
| [`containers/`](containers/) | Shared images: DVC restore, model-weight fetch, end-to-end test runner |
| [`infrastructure/`](infrastructure/) | Firestore rules and staff-claim tool (`firebase/`), Pulumi infrastructure code (`gcp/`) |
| [`tests/ms4/`](tests/ms4/), [`.github/workflows/`](.github/workflows/) | System tests and CI ([testing guide](docs/ms4/testing.md)) |
| [`docs/`](docs/) | Design, API contract, runbooks, model reports and evidence |
| `results/`, `raw/`, `.dvc/` | DVC pointers to versioned data and model artifacts |

### 1.1 Frontend

The frontend is a single-page web app for shelter staff. Staff use it to register animals at intake, see each animal's predicted adoption chances, act on suggestions, and check how the models are doing. Source: [`src/frontend-app/my-app/`](src/frontend-app/my-app/).

![Dashboard in mock mode](docs/evidence/ms4/frontend/dashboard.png)
![Animal profile panel (Luna, day 14)](docs/evidence/ms4/frontend/animal_profile.png)

#### Tech stack

| | |
|---|---|
| Framework | React 19 + TypeScript, built with Vite |
| Styling | Tailwind CSS 4 |
| Routing | React Router (data router, so the intake form can block navigation when there are unsaved changes) |
| Sign-in | Firebase Authentication: email and password, or Google |
| Mock backend | Mock Service Worker (MSW): answers every API call in the browser, so the app runs without a backend |
| Serving | nginx, in a two-stage Docker image (Node 24 builds the app, nginx serves the static files) |

#### Pages

| URL | Page | What staff do there |
|---|---|---|
| `/` | Landing | Product overview, links to sign in or register |
| `/login` | Sign in | Email and password, or Google |
| `/register` | Register | Create an account and an organization workspace |
| `/invite` | Accept invitation | Join a teammate's workspace from an invitation link |
| `/dashboard` | Today's Priorities | Stat cards, a searchable and filterable table of animals in care with their predictions, and a detail panel for each animal (suggestions, photos, predictions) |
| `/intake/new` | New intake | Register a new animal in five steps (see [3.1](#31-frontend)) |
| `/animals/:animalId/edit` | Edit profile | The same five steps, prefilled from the saved animal |
| `/monitoring` | Model Monitoring | Prediction status, current prediction distributions, plain-language model descriptions, staff feedback on model suggestions |
| `/shelter` | Shelter profile | Organization name and details |
| `/workspace` | Workspace | The owner invites and removes staff members |

Every value that comes from a model, a rule or a template carries a small source badge. Hovering over or clicking it shows where the value came from: a model, a rule, a template, or staff. This lets staff tell predictions apart from their own entries.

#### Code organization

```
src/frontend-app/my-app/
├── Dockerfile               # build with Node, serve with nginx
├── nginx.conf               # mock-mode image: SPA routing and caching
├── nginx.firebase.conf      # live image: also proxies /api/v1/ to the BFF
├── public/                  # static files, incl. the MSW service worker
└── src/
    ├── App.tsx              # route table
    ├── pages/               # one file per URL above
    ├── components/          # UI by area: dashboard, detail, intake (5 steps), monitoring, layout, auth, common
    ├── services/            # api.ts: all BFF calls and Firebase sign-in; intakeAi.ts: intake model steps
    ├── lib/                 # pure logic: intake state machine, rules, formatting, edit diffing
    ├── config/              # env flags, rule tables, Austin model vocabularies
    ├── mocks/               # MSW handlers and seed data (mock mode)
    └── types/               # TypeScript types matching the API contract
```

#### Mock mode and live mode

The app runs in one of two modes, chosen at build time:

- **Mock mode.** MSW answers all `/api/v1` requests in the browser from seed data in `src/mocks/`. No backend, Firebase project or model service is needed. Any well-formed email and any non-empty password signs in. Mock data lives in memory and resets on page reload. A banner at the top of the page shows that mock mode is on.
- **Live mode.** Requests go to the BFF at `VITE_API_BASE_URL`. Staff sign in with Firebase, and their data is stored in Firestore and Cloud Storage. The models run in the MS3 inference containers.

### 1.2 BFF API

The backend-for-frontend (BFF) is the only service the browser calls. It is a FastAPI app under `/api/v1` that:

- **Authenticates staff.** It verifies the Firebase ID token on every request (including revocation and a verified email) and resolves the caller's organization workspace. Owners invite staff by email; invited staff join with a single-use code.
- **Stores records.** Intakes, shared drafts, animals, suggestions and the shelter profile live in Firestore, scoped to the workspace. Photos go to a private Cloud Storage bucket and are served through signed links that expire within 10 minutes.
- **Runs the models.** It calls the Gateway for photo scores (Pawpularity), breed candidates (breed) and Austin's 30-day adoption probability and remaining stay, then returns display-ready values, each with a source badge (`model`, `rule`, `template`, `staff` or `llm`). A failed model call becomes a `model_error` value, not an HTTP error.
- **Drafts text (optional).** It can draft an adoption description from confirmed intake fields and explain an animal's saved Austin estimates. With Vertex AI disabled it uses labeled templates; the browser never calls the text provider. [Setup, demo and fallback behavior](docs/ms4/staff_text_assistance.md).

It has 35 operations in eight groups: auth and workspaces, intake, shared drafts, animals, suggestions, dashboard, monitoring, and models and shelter. The [API contract](docs/ms4/backend_api_contract.md) explains them; [`openapi.yaml`](docs/ms4/openapi.yaml) is the machine-readable specification.

```
src/firebase-bff/
├── Dockerfile               # uv-locked Python image, runs uvicorn on :8000
├── app.py                   # all /api/v1 routes, auth dependency, Gateway calls, signed photo links
├── models.py                # Pydantic request bodies (validation limits)
├── domain.py                # prediction shaping: Austin inputs/outputs, photo and breed scores, staleness
├── store.py                 # Firebase Admin: token checks, workspaces, invitations, Firestore and Cloud Storage
├── llm_text.py              # optional Vertex AI description and explanation, with template fallback
├── model_catalog.json       # static model descriptions served by GET /models
└── tests/                   # unit and route tests with an in-memory store and fake Gateway
```

### 1.3 Model services

The inference Gateway routes requests to the independently containerized breed, Pawpularity, Austin and legacy Adoption Speed services. The staff workflow uses breed for species and breed suggestions, Pawpularity for photo scores, and Austin for 30-day adoption probability and remaining stay. See [serving and artifact versions](docs/distributed-inference.md) and [Austin model evidence](docs/austin_ms4_training.md).

---

## Part 2 — Setup instructions

### 2.1 Frontend

#### Configuration

All variables are read at **build time**: Vite writes them into the JavaScript bundle, so changing one means rebuilding. For local development, copy [`.env.example`](src/frontend-app/my-app/.env.example) to `.env.local` in the same folder.

| Variable | Default | Meaning |
|---|---|---|
| `VITE_USE_MOCK` | `true` for `npm run dev`; `false` for `npm run build` | `true` = mock mode, `false` = live mode |
| `VITE_API_BASE_URL` | `/api/v1` | Prefix for every API request |
| `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_APP_ID` | none | Firebase Web app settings (live mode only). These values are public by design; access is enforced by the BFF. |

#### Run the frontend on its own (mock mode)

Requires Node.js 24 ([`.nvmrc`](src/frontend-app/my-app/.nvmrc)).

```bash
cd src/frontend-app/my-app
npm ci
npm run dev
```

Open **http://localhost:5173** and sign in with any email and password. Code changes reload in the browser automatically.

To run the production build in a container instead, from the repository root:

```bash
docker compose up --build frontend
```

Open **http://localhost:3001**. [`compose.yaml`](compose.yaml) builds this image in mock mode by default (`FRONTEND_USE_MOCK=true`). It uses port 3001 so it can run next to the full stack on 3000; set `MOCK_FRONTEND_PORT` to change it. Stop it with `docker compose stop frontend`. To run the frontend in live mode with the BFF and the model services, see [2.3](#23-full-stack-with-containers).

#### Checks

```bash
cd src/frontend-app/my-app
npm run lint       # ESLint
npm run typecheck  # TypeScript
npm run build      # type-check, then production build into dist/
```

Run `npm test` for the frontend unit tests. The [local testing guide](docs/ms4/testing.md#run-the-tests-locally) includes commands for the backend suite, Chromium browser checks, and the end-to-end Compose test.

[M4 CI](.github/workflows/m4-ci.yml) builds and lints the application, runs the unit, integration, and system tests, and enforces a minimum of 50% backend line coverage. The recorded run passed 68 backend tests, 18 frontend unit tests, four browser tests, and the seven-container staff intake test. Backend line coverage was 76%. [CI results and reports](docs/evidence/ms4/tests/ci-results.md)

### 2.2 BFF API and model services

The BFF and the model services run as part of the full stack in [2.3](#23-full-stack-with-containers); they need no separate setup. The team's Firebase project (`furcast-3ccfe`), Firestore database, photo bucket and released model weights already exist, and `./furcast up` configures the containers to use them.

Only for a different environment:

- **A new Firebase project or bucket:** follow the [Firebase integration checklist](docs/ms4/firebase-integration-checklist.md), then override the defaults with environment variables or an `--env-file` (template: [`.env.firebase.example`](.env.firebase.example)).
- **New model weights:** stage a release with the [inference runbook](docs/distributed-inference.md#local-runbook), or delete `.furcast-serving/` so the next `./furcast up` fetches the released weights again.
- **Vertex AI text features:** see the [staff text assistance guide](docs/ms4/staff_text_assistance.md). They are off by default, and the app uses labeled templates.
- **Backend tests without cloud access:** `bash scripts/run_ms4_backend_tests.sh` and the fixture stack in the [testing guide](docs/ms4/testing.md#run-the-tests-locally).

### 2.3 Full stack with containers

Prerequisites:

- Docker and the Google Cloud CLI.
- A Google account with access to both GCP projects: `ac215-508611` (model weights and the photo bucket `gs://ac215-furcast`) and `furcast-3ccfe` (Firebase Authentication and Firestore). Ask a project owner to add the exact account you sign in with below.
- Sign in once per machine with that account:

  ```sh
  gcloud auth application-default login
  ```

Then start all seven services (frontend, BFF, Gateway, and four model services) from the repository root:

```sh
./furcast up
```

No configuration file is needed. On the first run, `./furcast up` downloads the released model weights into `.furcast-serving/` with a one-off container ([`compose.models.yaml`](compose.models.yaml)) and generates a local photo-link signing key in `.furcast-local.env`. The public Firebase Web config, the Firebase project, and the photo bucket are defaults in [`compose.firebase.yaml`](compose.firebase.yaml). Later runs reuse the weights and the key. The first run takes several minutes while images build.

| Service | Local URL |
|---|---|
| Staff app (frontend) | **http://localhost:3000** |
| BFF API | **http://localhost:9000/api/v1**, also proxied at http://localhost:3000/api/v1 (the browser uses the proxy) |
| Inference Gateway | **http://localhost:8080** (interactive model docs at `/docs`) |

The models take about a minute to load after startup.

| Command | Action |
|---|---|
| `./furcast up` | Build and start (run again after code changes) |
| `./furcast ps` | Show container status; models show `healthy` when ready |
| `./furcast logs` | Follow the logs |
| `./furcast down` | Stop and remove the containers; weights and key are kept |

`make up`, `make ps`, `make logs` and `make down` are equivalent. Set `FRONTEND_PORT=3001` or `BFF_PORT=9001` if a port is taken. On Apple Silicon the four model services run as `linux/amd64` under emulation, because their lockfiles target x86-64.

If `/api/v1/auth/session` returns 503, the signed-in Google account lacks access to `furcast-3ccfe`. IAM changes can take a few minutes to apply.

**Without access to the team's GCP projects** (for example, as a reviewer), either ask the team to add your Google account, or use one of these. Neither needs cloud credentials:

- **The complete UI with built-in data:** `docker compose up --build frontend`, then open http://localhost:3001. This is mock mode ([1.1](#mock-mode-and-live-mode)). Any email and password sign in.
- **The full seven-container stack with deterministic fixture models:** `bash tests/ms4/run_compose_test.sh` runs the staff intake workflow end to end through the frontend, BFF and Gateway in a browser. It uses port 3000, so run `./furcast down` first. Browser test prerequisites are in the [testing guide](docs/ms4/testing.md#run-the-tests-locally).

---

## Part 3 — Usage guidelines

### 3.1 Frontend

**Signing in.** In live mode, register at `/register` with an email and password, or use Google. Verify your email address, then create your organization. The owner can invite staff from `/workspace`. Invited staff open the link, sign in with the invited email address, and join the workspace.

**Daily work: the dashboard (`/dashboard`).** The table lists the animals in care with three predictions: the chance of adoption in the next 30 days, the expected remaining stay, and the photo score. Search by name or breed, filter by species and age group, or sort by any prediction. Click an animal to open its detail panel. The panel shows its photos and predictions, plus suggestions such as "Add a description". Mark a suggestion done or dismiss it, or add your own. **Explain these estimates** in the animal panel explains the saved Austin estimates for that animal. **About these predictions** is the general guide.

**Registering a new animal (`/intake/new`).** Each step is editable as soon as it opens. **Save Draft** keeps your progress if you leave the page.

1. **Upload Photos.** Add up to five JPEG or PNG photos, 8 MB each at most. Each photo gets a photo score. The highest-scoring photo is marked **Suggested cover**, and clicking a photo makes it the cover. The breed model then runs on the cover photo.
2. **Basic Info.** The breed model's most likely breed is shown with its top candidates, and Species and Breed are filled in from it. Check them and change them if needed. You can pick a breed from the list (filtered by species) or type any breed. Then add the approximate age, coat color and whether the animal is a mixed breed.
3. **Profile Details.** Name, intake date, sex, intake type and condition, spay/neuter and vaccination status, compatibility with kids, dogs and cats, and notes. **Save & draft description** drafts a short adoption profile from confirmed intake fields. In live mode the BFF can use Vertex AI; in mock mode or when generation is unavailable, the staff member sees a labeled template.
4. **Description Draft.** Review the source label, edit or regenerate the draft, and approve the text before publishing.
5. **Review & Publish.** Check everything. Each block has an **Edit** link that goes back to its step. **Publish** creates the animal, computes its adoption predictions, and adds it to the dashboard.

**Editing an animal (`/animals/:id/edit`, or Edit profile in the detail panel).** This page uses the same five steps, prefilled with the saved values. Photos you add or remove are saved right away. If you remove the cover photo, the highest-scoring remaining photo becomes the cover. All other changes are saved together with **Save changes** in the last step, **Review & Save**.

**Monitoring (`/monitoring`).** Shows how many predictions are up to date and how today's predictions are distributed. It also explains each model in plain language, with technical details folded away, and shows how often staff changed the models' suggestions.

### 3.2 API

The BFF API is at **http://localhost:9000/api/v1** once the stack is up. The [API contract](docs/ms4/backend_api_contract.md) explains every endpoint, and the [OpenAPI specification](docs/ms4/openapi.yaml) gives the request and response schemas. You can open the spec in any OpenAPI viewer, such as [Swagger Editor](https://editor.swagger.io/).

Check that the services are up. Neither call needs a token:

```sh
curl http://localhost:9000/api/v1/health   # BFF: {"status":"ok",...}
curl http://localhost:8080/api/ready       # Gateway: {"status":"ready","models":{"breed":true,...}}
```

All other BFF endpoints need a Firebase ID token for a signed-in, email-verified staff account. Without one they return `401 UNAUTHORIZED`:

```sh
curl http://localhost:9000/api/v1/auth/session
# {"error":{"code":"UNAUTHORIZED","message":"Sign in to continue."}}
```

To call them by hand, sign in to the app, copy the `Authorization: Bearer …` header from any `/api/v1` request in the browser's developer tools (Network tab), and send it:

```sh
TOKEN=...   # the part after "Bearer "
curl -H "Authorization: Bearer $TOKEN" http://localhost:9000/api/v1/auth/session
curl -H "Authorization: Bearer $TOKEN" "http://localhost:9000/api/v1/animals?sort=pAdoptNext30&order=desc&pageSize=5"
```

Every value from a model carries a `sourceInfo` object with the model name, version and computation time. A model that is down returns `"status": "model_error"` on that value, and the rest of the response still succeeds. The Gateway's interactive docs at http://localhost:8080/docs let you call the four models directly with a photo or JSON input.
