# FurCast application design

FurCast is a desktop-first intake and monitoring application for shelter staff.
Staff review photo scores and breed suggestions, confirm profile attributes,
and see the estimated adoption probability and remaining stay for an animal in care.

## Interface and user flows

The Milestone 2 Breed interface demonstrated the upload-and-results interaction.
The Milestone 4 dashboard brings that interaction into a staff intake workflow.

| Milestone 2 upload prototype | Milestone 4 dashboard |
| --- | --- |
| ![Breed identification prototype screenshot](../figures/breed_ui_running.png) | ![Dashboard screenshot with live predictions](../evidence/ms4/frontend/dashboard.png) |

1. A staff member signs in, opens **New Intake**, and uploads a JPEG or PNG.
2. The upload screen shows a loading state followed by the photo score and ranked breed suggestions. The staff member confirms species and profile details.
3. The staff member reviews the template description and publishes the intake. The confirmation screen and the dashboard detail panel display the adoption probability and remaining stay. Results can show a lower bound, unavailable data, or a model error.
4. Staff can open [an existing animal's detail panel](../evidence/ms4/frontend/animal_profile.png), edit a profile, or use Model Monitoring to filter animals requiring review.

## Solution architecture

```mermaid
flowchart TB
    Staff["Shelter staff · React dashboard"] --> Edge["nginx · same-origin /api/v1"]
    Staff --> Auth["Firebase Authentication"]
    Edge --> BFF["FastAPI · Firebase BFF"]
    BFF --> Auth
    BFF --> Store["Firestore and private Cloud Storage"]
    BFF --> Gateway["FastAPI · inference Gateway"]
    Gateway --> Workers["Breed, Pawpularity, Austin and Adoption Speed workers"]
```

## Technical architecture and code organization

| Layer | Technology and responsibilities | Repository |
| --- | --- | --- |
| Presentation | React, TypeScript and Vite. Pages manage staff workflows, the API client supplies bearer tokens, and nginx serves assets and proxies the API. | [Frontend](../../src/frontend-app/my-app) |
| Application API | FastAPI and Pydantic. The BFF verifies Firebase staff access, manages intake and profile state, validates uploads, and assembles model outputs for the UI. | [BFF](../../src/firebase-bff) |
| Identity and storage | Firebase Authentication, Firestore transactions for publication, and GCS for private media. The BFF serves short-lived signed media links. | [Firebase setup](firebase-integration-checklist.md) |
| Inference | Independent workers behind a FastAPI Gateway. Breed and Pawpularity consume images, Austin consumes shelter features, and Adoption Speed accepts prepared PetFinder rows. | [Serving](../../src/distributed-inference) |
| Data science | Source-specific collection and preprocessing, versioned artifacts, training and evaluation. Release manifests pair serving models with their preprocessors. | [Collection](../../src/data-collector) · [Processing](../../src/data-processor) · [Training](../../src/model-training) |
| Verification | Node's test runner, Python unittest, Playwright Chromium, coverage.py, Docker Compose, and GitHub Actions. | [Frontend/system](frontend_testing.md) · [Backend/coverage](../ms4_backend_testing.md) |

## Data flow

```mermaid
flowchart TB
    Sources["Austin shelter records and image datasets"] --> Prepare["Versioned ingestion and preprocessing"]
    Prepare --> Train["Training and evaluation"]
    Train --> Release["Released models, preprocessors and schemas"]
    Release --> Predict["Gateway and inference workers"]
    Intake["Staff photo and profile inputs"] --> BFF["Firebase BFF"]
    BFF --> Predict
    Predict --> BFF
    BFF --> Record["Persist profile, photo metadata and predictions"]
    BFF --> Dashboard["Render scores, breed candidates and Austin estimates"]
```

## Runtime sequence for publishing an intake

```mermaid
sequenceDiagram
    actor Staff
    participant UI as React dashboard
    participant BFF as Firebase BFF
    participant GW as Inference Gateway
    participant Data as Firestore and GCS
    Staff->>UI: Sign in and select a photo
    UI->>BFF: Create intake and upload photo with staff token
    BFF->>Data: Save photo and draft metadata
    UI->>BFF: Rate photos and estimate breed
    BFF->>GW: Forward the image to model workers
    GW-->>BFF: Photo score and breed candidates
    BFF-->>UI: Return candidate results
    Staff->>UI: Confirm details and publish
    UI->>BFF: Submit reviewed intake
    BFF->>GW: Request Austin predictions from current features
    GW-->>BFF: Adoption probability and remaining stay
    BFF->>Data: Publish the animal record
    BFF-->>UI: Return published profile and predictions
    UI-->>Staff: Display prediction values
```

## API contract summary

Paths below use the `/api/v1` prefix. Staff routes require a verified Firebase
bearer token with the staff claim. See the [BFF contract](backend_api_contract.md)
and [OpenAPI specification](openapi.yaml) for errors, status enums and full schemas.

| Method and path | Request | Response |
| --- | --- | --- |
| `GET /health` | No body | BFF process status |
| `GET /auth/session` | Staff bearer token | Staff identity and role |
| `GET /animals` | Search, filter, sort and paging parameters | Paginated animal summaries |
| `GET /animals/{id}` | Animal ID | Profile, photos, suggestions and model results |
| `POST /intakes` | Staff token | New intake ID and status |
| `POST /intakes/{id}/photos` | Multipart `files` | Uploaded photo IDs and preview URLs |
| `POST /intakes/{id}/photos/rate` | Optional photo IDs | Scores and suggested cover |
| `POST /intakes/{id}/estimate` | Cover photo ID | Breed candidates and derived attributes |
| `POST /intakes/{id}/publish` | Reviewed profile, model inputs, and edits | Published animal with predictions |
| `PATCH /animals/{id}` | Changed profile fields | Updated animal and predictions |
| `GET /monitoring/predictions` | Staff token | Counts and score distributions |

The browser reaches the local frontend at `http://127.0.0.1:3000` and the BFF through the same-origin `/api/v1` path. The inference Gateway is reachable at `http://127.0.0.1:8080` in the Firebase Compose setup. See the [startup instructions](firebase-integration-checklist.md#run-and-verify).
