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

**MS1 wireframes.** _To be added._

**MS2 prototypes.** Milestone 2 had two separate single-purpose pages, one per model:

| Photo assessment (Pawpularity) | Breed identification |
|---|---|
| ![MS2 Pawpularity photo assessment page](docs/evidence/ms2/pawpularity-20261022/web-success.jpg) | ![MS2 breed identification page](docs/figures/breed_ui_running.png) |
| Upload one photo and get an engagement score out of 100. The page states that the score is not an adoption probability. | A "New Friend Profile" page: upload a photo, then **Analyze breed** fills in a profile summary with the top breed candidate. |

**What carried over into MS4.** The MS2 breed page's layout became the MS4 intake page: a dark sidebar, step cards on the left, and a Profile Summary on the right. MS4 merges the two prototypes into one intake flow. Each uploaded photo gets a photo score, and the breed model runs on the best photo. MS4 also adds the dashboard, model monitoring, and workspace pages, all behind staff sign-in. MS2's habit of saying what a score does *not* mean carries over too: every model value has a source badge, and the photo score is labeled "not an adoption probability".

### 1.2 MS4 screens

Every signed-in page shares a sidebar with Dashboard, New Intake, Model Monitoring, Shelter Profile and Workspace.

| Screen | URL | Purpose |
|---|---|---|
| Landing, Sign in, Register, Accept invitation | `/`, `/login`, `/register`, `/invite` | Account and workspace access (Firebase: email and password, or Google) |
| Dashboard ("Today's Priorities") | `/dashboard` | Animals in care with their predictions, and a detail panel per animal |
| New Intake ("New Friend Profile") | `/intake/new` | Register a new animal in five steps |
| Edit profile | `/animals/:animalId/edit` | The same five steps, prefilled from the saved animal |
| Model Monitoring | `/monitoring` | Prediction status, distributions, and plain-language model descriptions |
| Shelter Profile, Workspace | `/shelter`, `/workspace` | Organization details; the owner manages staff members |

The screenshots below were taken in **mock mode** (`npm run dev`), where the app's own seed data answers API calls instead of the backend. The breed result and photo scores are therefore fixture values, not real model outputs for these photos. The yellow banner at the top of each page marks mock mode.

### 1.3 Primary user flow: registering a new animal

A staff member takes in a new dog, photographs it, and creates its profile. Each step's card unlocks when the previous step is done. The Profile Summary on the right fills in as the staff member goes.

**Start.** New Intake opens with step 1 active and steps 2–5 locked.

![New intake, empty](docs/evidence/ms4/frontend/flow/03-intake-start.png)

**Step 1 — Upload Photos.** The staff member adds up to five photos. Each photo is scored by the Pawpularity model, and the highest-scoring photo becomes the **Suggested cover**. The breed model then runs on the cover photo.

![Step 1: photos with scores and suggested cover](docs/evidence/ms4/frontend/flow/04-step1-upload-photos.png)

**Step 2 — Basic Info.** The breed model's top candidates are listed with their probabilities. Species and Breed are filled in from the most likely breed, and the staff member can change either. The breed list is filtered by species and also accepts free text. The approximate age is converted to days for the adoption model, and the age group is filled in from it.

![Step 2: breed candidates and prefilled attributes](docs/evidence/ms4/frontend/flow/05-step2-basic-info.png)

**Step 3 — Profile Details.** Name, intake date, and the intake fields the adoption model uses (sex, intake type, intake condition), plus profile-only fields such as vaccination status and compatibility with kids and other pets. **Save & draft description** writes a description from a template.

![Step 3: profile details](docs/evidence/ms4/frontend/flow/06-step3-profile-details.png)

**Step 4 — Description Draft.** The drafted description can be edited or regenerated. It comes from a fixed template, not from a language model; the source badge says so.

![Step 4: template description](docs/evidence/ms4/frontend/flow/07-step4-description.png)

**Step 5 — Review & Publish.** One summary of everything entered, with an **Edit** link back to each step.

![Step 5: review](docs/evidence/ms4/frontend/flow/08-step5-review.png)

**Published.** Publishing creates the animal and computes its adoption predictions: the chance of adoption in the next 30 days and the estimated remaining stay. The new animal then appears on the dashboard. In mock mode these two predictions show "Not available", because mock mode has no model output for new records.

![Published confirmation](docs/evidence/ms4/frontend/flow/09-published.png)

### 1.4 Primary user flow: daily review on the dashboard

**Dashboard.** "Today's Priorities" lists the animals in care with three predictions: adoption in the next 30 days, estimated remaining stay, and photo score. Staff can search, filter by breed and age, and sort by any column. Animals outside the adoption model's range (more than 60 days in the shelter) say so instead of showing a number.

![Dashboard](docs/evidence/ms4/frontend/flow/01-dashboard.png)

**Animal detail.** Clicking an animal opens a side panel with its photos, photo score, predictions, breed result and suggestions (for example, "Another photo scored higher than this cover"). Staff mark suggestions done or dismiss them. The pencil icon opens the Edit profile page.

![Animal detail panel](docs/evidence/ms4/frontend/flow/02-animal-detail.png)

**Model Monitoring.** Shows how many animals have predictions and how today's predictions are distributed. Each model is explained in plain language, with technical details folded away.

![Model Monitoring](docs/evidence/ms4/frontend/flow/10-monitoring.png)

---

## 2. Solution Architecture

_To be written._

---

## 3. Technical Architecture

_To be written._

---

## 4. Data Flow Diagram

### Austin estimates: from shelter records to the dashboard

The Austin pipeline starts with historical shelter records. At intake, staff supply facts about **one** animal; the app uses previously trained models to score that animal. The two paths meet at the model service.

```mermaid
flowchart TD
    subgraph prep["Offline: prepare data and train"]
        A["Austin Animal Center: current and legacy intake and outcome records"] --> B["Collect four source tables into raw.zip"]
        B --> C["Pair intakes with outcomes and prepare features and labels"]
        C --> D["Current data: train the Cox remaining-stay model"]
        C --> E["Combined data: train the LightGBM adoption model"]
        D --> F["Selected models and their matching preprocessors"]
        E --> F
    end

    subgraph live["Live: publish an animal and display estimates"]
        H["Staff confirms intake fields in the web app"] --> I["Firebase BFF builds the Austin input, including days in shelter"]
        I --> J["Inference gateway"]
        J --> K["Austin service applies each model's preprocessor and predicts"]
        K --> L["Gateway returns both estimates to the BFF"]
        L --> N["BFF saves the animal and predictions in Firestore"]
        N --> O["Dashboard reads the saved results through the BFF"]
    end

    F -.->|Staged separately for serving| K
```

- **Training:** The workflow prepares both datasets but trains one selected model per run. The combined dataset adds legacy episodes only to training; its validation and test records come from current data. A new training run does not automatically replace a serving model.
- **What the two numbers mean:** LightGBM estimates the chance of adoption in the **next 30 days** for an animal still in care. Cox estimates the **median time remaining until any exit**, including transfer or adoption. Each uses its own matching preprocessor.
- **Where photos go:** Intake photos are stored in private Cloud Storage. Pawpularity scores photos and the breed model examines the selected cover. Austin receives the staff-confirmed intake fields, not the photo bytes.

Sources: [Austin data and training workflow](src/ml-workflow/austin_los/README.md) · [serving artifact staging](src/distributed-inference/stage_artifacts.py) · [inference gateway](src/distributed-inference/furcast_serving/gateway.py) · [Firebase BFF](src/firebase-bff/app.py).

---

## 5. Sequence Diagram

### Staff publishes a reviewed intake

This is the live API path for **Review & Publish** in section 1.3. The staff member has already signed in, reviewed the intake fields, and optionally chosen a cover photo.

```mermaid
sequenceDiagram
    participant UI as Staff web app
    participant B as Firebase BFF
    participant DB as Firestore
    participant G as Inference gateway
    participant M as Model services

    UI->>B: POST /api/v1/intakes/{id}/publish (final fields and draft version)
    B->>B: Verify Firebase identity and workspace access
    B->>DB: Read the draft in this workspace
    DB-->>B: Draft, version and photo references
    alt Submitted version is stale
        B-->>UI: 409 Conflict — reload the draft
    else Draft is current
        opt A cover photo was selected
            Note over B: Read cover bytes from private Cloud Storage
            loop Pawpularity first, then Breed
                B->>G: Send selected cover
                G->>M: Call the corresponding photo model
                M-->>G: Model result
                G-->>B: Return score or breed candidates
            end
        end
        alt At most 60 days in shelter
            B->>G: POST /api/predict/austin with confirmed intake fields
            G->>M: Austin predicts adoption chance and remaining stay
            M-->>G: Prediction response
            G-->>B: Return Austin results or report service failure
        else More than 60 days in shelter
            Note over B: Skip Austin and record outside_model_window
        end
        B->>DB: In one transaction, create the animal and mark the draft published
        DB-->>B: Commit succeeds
        B-->>UI: 201 Created with the saved animal and prediction statuses
    end
```

The BFF waits for the applicable model calls before saving. If Austin is unavailable, the BFF records `model_error` and can still publish the profile; it does not substitute a prediction of zero. Firestore checks the revision again inside the transaction so a concurrent edit cannot be silently overwritten. When staff open the animal from the dashboard, the BFF reads the saved record without running Austin again.

Sources: [publish handler and dashboard reads](src/firebase-bff/app.py) · [Firestore transaction](src/firebase-bff/store.py) · [gateway routes](src/distributed-inference/furcast_serving/gateway.py).

---

## 6. API Contract Summary

_To be written._

---

## 7. Code Organization

_To be written._
