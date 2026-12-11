# FurCast — Application Design Document

This document describes the FurCast application's user interface, architecture, data flow and code organization for Milestone 4. For setup and run instructions, see [README.md](README.md).

| Section | Contents |
|---|---|
| [1](#1-user-interface-mockups--wireframes) | User interface mockups and wireframes, and the primary user flows |
| [2](#2-solution-architecture) | Solution architecture |
| [3](#3-technical-architecture) | Technical architecture |
| [4](#4-data-flow-diagram) | Data flow diagram |
| [5](#5-sequence-diagram) | Sequence diagram |
| [6](#6-api-contract-summary) | API contract summary |
| [7](#7-code-organization) | Code organization |

---

## 1. User Interface Mockups / Wireframes

FurCast is used by animal shelter staff. Its interface has two jobs: registering an animal at intake, with help from the photo and breed models, and showing each animal's predicted adoption chances so staff can decide whom to promote first.

### 1.1 Earlier prototypes (MS1 / MS2)

**MS1 wireframes.** Milestone 1 sketched the whole staff app as static mockups with made-up data: a dashboard and a five-step intake page.

| Dashboard with animal detail panel | New intake |
|---|---|
| ![MS1 dashboard wireframe: Today's Priorities table with priority tiers and an animal detail panel](docs/evidence/ms1/dashboard-wireframe.png) | ![MS1 intake wireframe: five step cards with photo ratings, attribute estimates, profile details and a description draft](docs/evidence/ms1/intake-wireframe.png) |
| "Today's Priorities" lists animals with an estimated remaining stay and a colored priority tier (Attention Needed, Moderate, Likely soon). The detail panel shows a photo score with written photo feedback, suggestions such as "Retake photo" and "Feature on homepage", and the action history. | Photos are scored and tagged ("Too dark", "Blurry"), and the best one is suggested as the cover. The models then estimate species, breed and coat color with a confidence badge; staff fill in profile details and get a drafted description to review. |

Several MS1 ideas were dropped once real models were connected. Priority tiers and color scales were removed because the models give no validated thresholds. Photo issue tags and the confidence badge were removed because the models do not produce them. The homepage feature was removed because there is no adopter-facing page. The single "estimated stay" became two separate predictions: the chance of adoption in the next 30 days and the median remaining stay until any exit.

**MS2 prototypes.** Milestone 2 had two separate single-purpose pages, one per model:

| Photo assessment (Pawpularity) | Breed identification |
|---|---|
| ![MS2 Pawpularity photo assessment page](docs/evidence/ms2/pawpularity-20261022/web-success.jpg) | ![MS2 breed identification page](docs/figures/breed_ui_running.png) |
| Upload one photo and get an engagement score out of 100. The page states that the score is not an adoption probability. | A "New Friend Profile" page: upload a photo, then **Analyze breed** fills in a profile summary with the top breed candidate. |

**What carried over into MS4.** The MS1 layout, which the MS2 breed page reused, became the MS4 intake page: a dark sidebar, step cards on the left, and a Profile Summary on the right. The MS1 dashboard became the MS4 dashboard, with its table, detail panel and suggestions. MS4 merges the two prototypes into one intake flow. Each uploaded photo gets a photo score, and the breed model runs on the best photo. MS4 also adds the dashboard, model monitoring, and workspace pages, all behind staff sign-in. MS2's habit of saying what a score does *not* mean carries over too: every model value has a source badge, and the photo score is labeled "not an adoption probability".

### 1.2 MS4 screens

Every signed-in page shares a sidebar with Dashboard, New Intake, Model Monitoring, Shelter Profile and Workspace.

| Screen | URL | Purpose |
|---|---|---|
| Landing, Sign in, Register, Accept invitation | `/`, `/login`, `/register`, `/invite` | Account and workspace access (Firebase: email and password, or Google) |
| Dashboard ("Today's Priorities") | `/dashboard` | Animals in care with their predictions (or past animals), and a detail panel per animal |
| New Intake ("New Friend Profile") | `/intake/new` | Register a new animal in five steps |
| Edit profile | `/animals/:animalId/edit` | The same five steps, prefilled from the saved animal |
| Model Monitoring | `/monitoring` | Prediction status, distributions, and plain-language model descriptions |
| Shelter Profile, Workspace | `/shelter`, `/workspace` | Organization details; the owner manages staff members |

The screenshots below were taken from the full local stack (`./furcast up`): the frontend calls the Firebase BFF, which calls the Inference Gateway and the Pawpularity, breed and Austin model containers. Photo scores, breed candidates, the description draft and the adoption predictions are real outputs for these photos and fields.

### 1.3 Primary user flow: registering a new animal

A staff member takes in a new dog, photographs it, and creates its profile. Each step's card unlocks when the previous step is done. The Profile Summary on the right fills in as the staff member goes.

**Start.** New Intake opens with step 1 active and steps 2–5 locked.

![New intake, empty](docs/evidence/ms4/frontend/flow/03-intake-start.png)

**Step 1 — Upload Photos.** The staff member adds up to five photos. Each photo is scored by the Pawpularity model, and the highest-scoring photo becomes the **Suggested cover**. The breed model then runs on the cover photo.

![Step 1: photos with scores and suggested cover](docs/evidence/ms4/frontend/flow/04-step1-upload-photos.png)

**Step 2 — Basic Info.** The breed model's top candidates are listed with their probabilities. Species and Breed are filled in from the most likely breed, and the staff member can change either. In the screenshot the model was unsure about this puppy ("Possibly mixed breed / uncertain"), so the staff member replaced Yorkshire Terrier with German Shepherd; the page still offers the model's breed through **Use this**. The breed list is filtered by species and also accepts free text. The approximate age is converted to days for the adoption model, and the age group is filled in from it.

![Step 2: breed candidates and prefilled attributes](docs/evidence/ms4/frontend/flow/05-step2-basic-info.png)

**Step 3 — Profile Details.** Name, intake date, and the intake fields the adoption model uses (sex, intake type, intake condition), plus profile-only fields such as vaccination status and compatibility with kids and other pets. **Save & draft description** starts a short adoption bio using the confirmed profile fields.

![Step 3: profile details](docs/evidence/ms4/frontend/flow/06-step3-profile-details.png)

**Step 4 — Description Draft.** The drafted description can be edited or regenerated. The source label identifies an AI draft, template fallback, or staff edit. The screenshot below shows an AI draft.

![Step 4: AI description draft](docs/evidence/ms4/frontend/flow/07-step4-description.png)

**Step 5 — Review & Publish.** One summary of everything entered, with an **Edit** link back to each step.

![Step 5: review](docs/evidence/ms4/frontend/flow/08-step5-review.png)

**Published.** Publishing creates the animal and computes its adoption predictions: the chance of adoption in the next 30 days and the estimated remaining stay. The new animal then appears on the dashboard.

![Published confirmation](docs/evidence/ms4/frontend/flow/09-published.png)

### 1.4 Primary user flow: daily review on the dashboard

**Dashboard.** "Today's Priorities" lists the animals in care with two predictions: adoption in the next 30 days and estimated remaining stay. The photo score is shown in each animal's detail panel. Staff can search by name or breed, filter by species and age group, and sort by name, days in shelter, or either prediction. A toggle switches between **In care** and **Past animals**, which shows each past animal's outcome and date. Animals outside the adoption model's range (more than 60 days in the shelter) say so instead of showing a number. The predictions are recomputed every day for the current days in shelter, and again right after a profile edit.

![Dashboard](docs/evidence/ms4/frontend/flow/01-dashboard.png)

**Animal detail.** Clicking an animal opens a side panel with its photos, photo score, predictions, breed result and suggestions (for example, "Another photo scored higher than the current cover."). Staff mark suggestions done or dismiss them. The pencil icon opens the Edit profile page. **Put on hold** marks an animal that is still in care but temporarily not open for adoption (medical, behavior, stray hold, foster or other): it gets a badge on the dashboard, is not counted as available and gets no suggestions, while its predictions keep updating. **Record outcome** records the exit reason (adopted, transferred, returned to owner, died, euthanized or other) and date, which closes the record.

![Animal detail panel](docs/evidence/ms4/frontend/flow/02-animal-detail.png)

**Model Monitoring.** Shows how many animals have predictions and how today's predictions are distributed. Each model is explained in plain language, with technical details folded away.

![Model Monitoring](docs/evidence/ms4/frontend/flow/10-monitoring.png)

---

## 2. Solution Architecture

> [!NOTE]
> **One workspace, from intake to daily review.** FurCast gives shelter employees one place to create animal profiles, review model estimates, and manage the records their team shares.

### System at a glance

```mermaid
flowchart TB
    Staff["Shelter staff and workspace owners"] --> Web["FurCast web app"]
    Web -->|Sign in| Auth["Firebase Authentication"]
    Web -->|Authenticated requests| API["FurCast application API"]
    API -->|Verify identity| Auth
    API -->|Read and write records| Records["Firestore · workspace records"]
    API -->|Store and retrieve photos| Photos["Private Cloud Storage · photos"]
    API -->|Request model estimates| Gateway["Inference gateway"]
    Gateway --> Models["Breed · Pawpularity · Austin"]
    API -.->|Optional bio drafts| LLM["Vertex AI Gemini (optional)"]

    classDef entry fill:#e0f2fe,stroke:#0369a1,color:#0c4a6e
    classDef application fill:#ccfbf1,stroke:#0f766e,color:#134e4a
    classDef managed fill:#f1f5f9,stroke:#475569,color:#1e293b
    classDef inference fill:#ede9fe,stroke:#6d28d9,color:#3b0764
    class Staff,Web entry
    class API application
    class Auth,Records,Photos,LLM managed
    class Gateway,Models inference
```

### Who owns each decision

| Responsibility | How the components work together |
| --- | --- |
| **Who can access a workspace** | Firebase Authentication identifies the user. The application API checks workspace membership and role before granting access to workspace data. A workspace owner manages staff invitations and membership. |
| **What becomes the shelter’s record** | Staff review and confirm the animal profile. The application API saves the published record and its prediction results in Firestore. Photos live in private Cloud Storage, with references kept in the record. |
| **How estimates reach staff** | The application API requests estimates through the inference gateway. The gateway routes requests to independently running model services. The application API returns the results in the context of the animal’s profile. It also refreshes the Austin estimates every day for animals in care, so staff see values for the current day. |

See [Technical Architecture](#3-technical-architecture) for the runtime and deployment layout, [Data Flow](#4-data-flow-diagram) for model inputs and outputs, and [Sequence Diagram](#5-sequence-diagram) for publish-time interactions.

---

## 3. Technical Architecture

[![FurCast technical architecture: code and CI, the model lifecycle, and the staff application connected to managed cloud services.](docs/figures/ms4/furcast-technical-architecture.svg)](docs/figures/ms4/furcast-technical-architecture.svg)

The React app is served by nginx, which forwards API requests to the FastAPI backend-for-frontend (BFF). The BFF manages workspace access, records and photos, and calls the inference gateway for Breed, Pawpularity and Austin predictions at publish, after profile edits, and in a daily background job that refreshes Austin estimates. Firebase Authentication, Firestore and GCS provide identity and storage; Gemini optionally assists with description drafts.

Model workflows prepare data, train and evaluate models, then hand selected artifacts to serving. Pre-commit hooks and GitHub Actions validate code, tests and container builds; deployment remains an explicit step.

[Editable diagram (.drawio)](docs/figures/ms4/furcast-technical-architecture.drawio) · [Implementation scope and references](docs/figures/ms4/furcast-technical-architecture-notes.txt)

---

## 4. Data Flow Diagram

A staff intake uses three kinds of predictions and an optional text draft. The two photo models read images; Austin reads the animal’s staff-confirmed intake fields and time in care. Gemini, when enabled, reads only staff-entered profile facts. The diagram follows each input to the result staff see.

[![FurCast data flow. Uploaded photos go to private Cloud Storage. Pawpularity scores the photos to suggest a cover; Breed Identification returns candidates from the selected cover. Austin uses confirmed fields to estimate adoption and remaining stay. Optionally, the BFF sends staff-entered profile facts to Vertex AI Gemini for a bio draft. The published record in Firestore supplies the dashboard.](docs/figures/ms4/austin-data-flow.svg)](docs/figures/ms4/austin-data-flow.svg)

| Model | What goes in | How staff use the result |
|---|---|---|
| **Photo Attractiveness (Pawpularity)** | Each uploaded photo, scored one at a time | Compare engagement scores (1–100) across photos. The highest successful score suggests a cover; staff can choose another. This score is not an adoption probability. |
| **Breed Identification** | The selected cover photo | Review up to three breed candidates and their uncertainty before confirming the animal’s profile. Austin uses the confirmed intake fields, not the raw breed scores. |
| **Austin** | Confirmed intake fields and days in care | LightGBM estimates the chance of adoption in the **next 30 days**, given the animal is still in care. Cox estimates the **median time remaining until any exit**, including adoption or transfer. The BFF recomputes both every day and after each profile edit, so the dashboard shows values for the current day. |
| **Gemini (optional text assistance)** | Staff-entered profile facts such as name, breed, sex, vaccination and compatibility; no IDs, dates, photos or model scores | Drafts a short adoption bio that staff edit or regenerate. When Gemini is disabled or fails, the BFF returns a template draft instead. |

<details>
<summary>Training data and model handoff</summary>

- **Pawpularity:** PetFinder.my photos and engagement scores train a Ridge regressor on frozen EfficientNet-B0 image features. The scaler is fitted on training data.
- **Breed Identification:** The served EfficientNet-B3 ranks 37 Oxford-IIIT Pet breeds. Its candidates support staff review; even a high score does not establish pedigree.
- **Austin:** Intake and outcome records are paired into shelter episodes. Current records train the Cox reference; eligible legacy episodes supplement only LightGBM training. Validation and test remain current. Each selected model is staged with its matching preprocessing; a training run does not automatically replace the serving model.

</details>

Implementation: [Pawpularity handoff](docs/pawpularity_handoff.md) · [Breed Identification](src/model-training/breed_identification/README.md) · [Austin workflow](src/ml-workflow/austin_los/README.md) · [inference gateway](src/distributed-inference/furcast_serving/gateway.py).

---

## 5. Sequence Diagram

During intake, staff can rate the uploaded photos, choose a cover, and review breed suggestions. The sequence below starts at **Review & Publish**: it shows which models run again, in what order, and when the dashboard can read their results.

[![Intake publish sequence. The BFF checks the draft version, scores the selected cover with Pawpularity, asks Breed Identification for candidates, and calls Austin with confirmed fields when eligible. Firestore saves the animal and marks the draft published before the app receives 201 Created.](docs/figures/ms4/intake-publish-sequence.svg)](docs/figures/ms4/intake-publish-sequence.svg)

**Draft vs. publish.** During photo review, `POST /api/v1/intakes/{id}/photos/rate` compares the requested photos and suggests a cover; `POST /api/v1/intakes/{id}/estimate` checks the cover staff select. At publish, the backend calls Pawpularity and then Breed Identification on **that cover only**. The published record stores its photo score and breed result alongside Austin’s estimates or their availability status.

<details>
<summary>What if a step is skipped or fails?</summary>

- **No cover:** The publish handler skips both image calls. It still evaluates Austin eligibility.
- **No Austin estimate:** For a new in-care animal, the backend calls Austin through shelter day 60. After that it saves `outside_model_window`; if an eligible model request fails, it records `model_error`. After publish, the BFF recomputes the estimate every day and after each profile edit until day 60 or until the animal's outcome is recorded; values from an earlier day that have not been refreshed yet are shown as not available. An unavailable prediction is not a zero probability.
- **Concurrent edit:** A stale draft returns `409 Conflict`. Firestore checks the revision again when writing. The app receives `201 Created` only after the animal is created and its intake marked published in the same transaction.

</details>

Implementation: [intake and publish handlers](src/firebase-bff/app.py) · [Firestore transaction](src/firebase-bff/store.py) · [gateway routes](src/distributed-inference/furcast_serving/gateway.py).

---

## 6. API Contract Summary

> [!NOTE]
> The staff application calls the backend-for-frontend (BFF) under `/api/v1`. The BFF calls the inference gateway under `/api/predict`.

Protected BFF requests carry `Authorization: Bearer <Firebase ID token>`. Workspace-scoped requests can select a workspace with `X-FurCast-Workspace`. Requests with bodies use JSON unless marked multipart. `/health` is a liveness check, and `/media/{photoId}` uses a signed URL.

### Core staff workflows

| Method | Path relative to `/api/v1` | Request | Successful response |
| --- | --- | --- | --- |
| `GET` | `/auth/session` | Firebase ID token and optional workspace header | `200` · Staff name, role, workspace ID and organization name |
| `GET` | `/auth/workspaces` | Firebase ID token | `200` · Array of accessible workspaces |
| `POST` | `/intakes` | No request body | `201` · `{intakeId, createdAt, status}` |
| `PUT` | `/intakes/{intakeId}` | `{version, fields}` | `200` · Updated draft `{version}` |
| `POST` | `/intakes/{intakeId}/photos` | Multipart `files` with JPEG or PNG images | `201` · `{photos}` with IDs, metadata and signed preview URLs |
| `POST` | `/intakes/{intakeId}/photos/rate` | `{photoIds}` or `{}` to rate all draft photos | `200` · Ratings by photo ID and suggested cover ID |
| `POST` | `/intakes/{intakeId}/estimate` | `{coverPhotoId}` | `200` · Breed candidates and uncertainty in `breedModel` |
| `POST` | `/intakes/description-draft` | `profile` and optional `attributes` and `ageGroup` | `200` · Description draft and source |
| `POST` | `/intakes/{intakeId}/publish` | `IntakeSubmission`, including `draftVersion` for a shared workspace | `201` · Published `Animal` with predictions or availability statuses |
| `GET` | `/animals` | Optional filters, sorting and pagination | `200` · Paginated `AnimalList` |
| `GET` | `/animals/{animalId}` | Animal ID in the path | `200` · Animal profile, photos and predictions |
| `PATCH` | `/animals/{animalId}` | `AnimalUpdate` (profile edits, `hold`, `status: "exited"` with `exitReason`, or on a past animal a changed outcome or `status: "in_care"` to revert it) and `revision` for workspace edits | `200` · Updated animal record |
| `GET` | `/monitoring/predictions` | No request body | `200` · Prediction status counts and histograms |

**Errors.** BFF errors use `{error: {code, message}}`. A `422 VALIDATION_ERROR` can include field paths, and a stale shared draft returns `409 VERSION_CONFLICT`.

<details>
<summary>Additional BFF endpoints (21 operations)</summary>

| Method | Path relative to `/api/v1` | Request | Successful response |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | `{organizationName}` and a Firebase ID token | `204` · Workspace created or already exists |
| `POST` | `/workspace/invitations` | `{email}` and owner access | `201` · Workspace ID, invitation code and expiration |
| `POST` | `/auth/accept-invitation` | `{workspaceId, code}` | `204` · Joined the workspace |
| `GET` | `/workspace/members` | Owner access | `200` · Workspace member list |
| `DELETE` | `/workspace/members/{uid}` | Member UID and owner access | `204` · Member removed |
| `GET` | `/intakes` | No request body | `200` · Shared draft summaries |
| `GET` | `/intakes/{intakeId}` | Intake ID in the path | `200` · Shared draft and its version |
| `GET` | `/intakes/{intakeId}/photos` | Intake ID in the path | `200` · `{photos}` with metadata and signed preview URLs |
| `DELETE` | `/intakes/{intakeId}/photos/{photoId}` | Intake and photo IDs in the path | `204` · Photo deleted |
| `GET` | `/media/{photoId}` | Photo ID and signed `expires` and `sig` query parameters | `200` · Image bytes |
| `GET` | `/dashboard/summary` | No request body | `200` · Dashboard summary |
| `POST` | `/animals/{animalId}/photo` | Multipart `file` with an optional `revision` query parameter | `200` · `AnimalPhotoUploadResponse` |
| `DELETE` | `/animals/{animalId}/photos/{photoId}` | Animal and photo IDs with an optional `revision` query parameter | `200` · Photo deletion result |
| `POST` | `/animals/{animalId}/suggestions` | Suggestion payload | `201` · `SuggestionChangeResponse` |
| `PATCH` | `/animals/{animalId}/suggestions/{suggestionId}` | New `status` and optional `expectedStatus` | `200` · `SuggestionChangeResponse` |
| `GET` | `/shelter` | No request body | `200` · Shelter profile |
| `PUT` | `/shelter` | `ShelterUpdate` | `200` · Updated shelter profile |
| `GET` | `/models` | No request body | `200` · Model catalog |
| `GET` | `/monitoring/services` | No request body | `200` · Service health and readiness summary |
| `GET` | `/monitoring/feedback` | Optional `window` query parameter | `200` · Staff feedback aggregates |
| `GET` | `/health` | No request body | `200` · BFF status, time and version |

</details>

### Inference gateway

| Method | Full gateway path | Request | Response |
| --- | --- | --- | --- |
| `POST` | `/api/predict/breed` | Multipart `file` | Breed candidates and uncertainty assessment |
| `POST` | `/api/predict/pawpularity` | Multipart `file` | Raw score, display score and score meaning |
| `POST` | `/api/predict/austin` | Confirmed intake fields and days in care | 30-day adoption probability and remaining-stay estimate or bound |
| `GET` | `/api/health` | No request body | Gateway liveness |
| `GET` | `/api/ready` | No request body | Per-model readiness, with `503` if degraded |

The gateway also exposes `GET /` for the Breed demo and `POST /predict-breed` as a compatibility alias.

[MS4 OpenAPI specification](docs/ms4/openapi.yaml) · [BFF contract and examples](docs/ms4/backend_api_contract.md) · [Inference gateway reference](docs/distributed-inference.md#architecture) · [MS3 module API](src/module-api/README.md)

---

## 7. Code Organization

FurCast organizes its source by responsibility. The staff frontend, application API, inference services, and data science stages have separate directories. Data science code is further grouped by model track. HTTP contracts connect the running services, while versioned datasets and model artifacts connect training to inference.

### Frontend and backend

| Repository path | Responsibility |
| --- | --- |
| [`src/frontend-app/my-app/`](src/frontend-app/my-app) | The React and TypeScript staff app. `src/pages/` holds route-level screens, `src/components/` holds shared UI components, and `src/hooks/` and `src/lib/` hold reusable client logic. `src/services/` handles API calls and Firebase sign-in, and `src/mocks/` supports local frontend development. The Dockerfile builds the app, and nginx serves it and forwards `/api/v1` to the BFF. |
| [`src/firebase-bff/`](src/firebase-bff) | The FastAPI backend-for-frontend owns staff-facing routes. `app.py` coordinates workspace access and intake operations and runs the daily prediction refresh, `models.py` defines request models, `store.py` handles identity and persistence, and `domain.py` maps model results to the application's prediction format. `llm_text.py` handles optional staff text assistance. |
| [`src/distributed-inference/`](src/distributed-inference) | The inference runtime. `furcast_serving/gateway.py` forwards prediction requests, and `service.py`, `schemas.py`, and `predictors.py` define worker endpoints, request shapes, and model loaders. The application runs separate Breed, Pawpularity, and Austin workers. |
| [`src/module-api/`](src/module-api) and [`src/deploy/cloud-run/austin/`](src/deploy/cloud-run/austin) | Earlier API entry points with their own checks. The distributed Austin worker reuses the predictor from the Austin serving code. |

The browser uses the BFF contract for profiles, photos, and prediction results. The BFF uses the gateway's model-specific contracts for inference. [BFF OpenAPI specification](docs/ms4/openapi.yaml) · [Inference API reference](docs/distributed-inference.md)

### Data science and model handoff

| Repository path | Responsibility |
| --- | --- |
| [`src/data-collector/`](src/data-collector) | Downloads Austin shelter records and provides utilities for fetching public data. |
| [`src/data-processor/`](src/data-processor) | Cleans data and prepares features for Austin shelter episodes, Oxford-IIIT Pet images, and Pawpularity data. |
| [`src/model-training/`](src/model-training) | Holds training, evaluation, and experiment code for Austin adoption probability and remaining stay, Breed, and Pawpularity. It also retains the earlier PetFinder Adoption Speed experiments. |
| [`src/model-deploy/`](src/model-deploy) and [`src/common/`](src/common) | Hold model-specific inference code and shared helpers, including Austin artifact handling. The inference workers adapt these entry points to HTTP. |
| [`src/ml-workflow/`](src/ml-workflow) | Coordinates the stages of each model's workflow. For example, the Austin workflow connects data collection, preprocessing, and training. |

DVC pointers under [`raw/`](raw) and [`results/`](results) track datasets and experiment outputs. The artifact staging code prepares released models and their associated preprocessors. Workers load the staged artifacts at startup. [Artifact staging](src/distributed-inference/stage_artifacts.py)

### Runtime configuration, infrastructure, and tests

| Repository path | Responsibility |
| --- | --- |
| [`furcast`](furcast), [`compose.firebase.yaml`](compose.firebase.yaml), and [`compose.inference.yaml`](compose.inference.yaml) | `./furcast up` brings up six application containers. The Firebase Compose file defines the frontend and BFF. The inference Compose file defines the gateway and three model workers. |
| [`compose.models.yaml`](compose.models.yaml) and [`containers/dvc/models.Dockerfile`](containers/dvc/models.Dockerfile) | Define the one-off job that downloads and stages released artifacts when they are missing. The local runner keeps the staged files in `.furcast-serving/` for later starts. |
| [`compose.yaml`](compose.yaml) and [`compose.photo.yaml`](compose.photo.yaml) | Provide development and data pipeline entry points. The root Compose file also defines the standalone mock frontend. |
| [`infrastructure/firebase/`](infrastructure/firebase), [`infrastructure/gcp/`](infrastructure/gcp), [`ops/monitoring/`](ops/monitoring), and [`scripts/`](scripts) | Hold Firebase setup utilities, GCP infrastructure and release scripts, monitoring configuration, and operational entry points. Runtime credentials are supplied outside version control. |
| [`compose.ms4-test.yaml`](compose.ms4-test.yaml), [`tests/ms4/`](tests/ms4), and component test directories | Unit and integration tests sit with their owning components. The system-test runner starts the same six service roles with deterministic fixtures. Playwright runs the browser through the frontend, BFF, and gateway. |
| [`.pre-commit-config.yaml`](.pre-commit-config.yaml), [`scripts/ci/`](scripts/ci), and [`.github/workflows/m4-ci.yml`](.github/workflows/m4-ci.yml) | Define local checks, job selection and runners, and the GitHub Actions builds, tests, coverage, and final status gate. [Test commands and reports](docs/ms4/testing.md) |
