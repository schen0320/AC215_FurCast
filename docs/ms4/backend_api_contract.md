# FurCast BFF — Backend API Contract (MS4, v0.4)

> **Status:** v0.4, matches the Firebase BFF in [`src/firebase-bff/app.py`](../../src/firebase-bff/app.py). Machine-readable version: [`openapi.yaml`](openapi.yaml) (OpenAPI 3.1, 0.4.0); keep the two in sync.
> **Authentication:** every endpoint except `GET /health` and the signed `GET /media/{photoId}` link requires a Firebase ID token and resolves to one organization workspace (§3.3).
>
> **Audience:** the teammate implementing the BFF (Python + FastAPI, run in Docker Compose) and the frontend (`src/frontend-app/my-app`).
> **Sources:** model fields are copied from code: `src/model-deploy/austin_los/prediction_schema.py`, `src/deploy/cloud-run/austin/server.py`, `src/module-api/app.py`, `src/model-deploy/breed_identification/predict.py`, `src/model-training/pawpularity/pawpularity_baseline.py`. Metrics are copied from MS3 README §1.5, `docs/reports/pawpularity/2026-10-19/metrics.json` and `results/breed_identification/experiments/product_v1/test_metrics.json`. Inventory: [`frontend_inventory.md`](frontend_inventory.md).
> Items marked **TBD** are open (§11). Rule tables are in Appendix A–F (status at the top of the appendix).

## Changelog

| Version | Date | Change |
|---|---|---|
| 0.1 | — | Dashboard contract for the prototype: [`src/frontend-app/docs/api-contract.md`](../../src/frontend-app/docs/api-contract.md). It covers summary, animals list/detail, PATCH suggestion, photo upload, Bearer auth and UPPER_SNAKE error codes. |
| 0.2 | 2026-11-28 | First BFF draft: snake_case, `{"error","code","fields"}`, `/animals` CRUD, `predictions` object with five statuses, Austin call rules. |
| **0.4.3** | 2026-12-01 | Description drafts (§4.4a) now give Gemini the staff-entered profile as JSON, adding `spayedNeutered`, `vaccination`, `specialNeeds` and `behaviorNotes` to the request, instead of placeholder names only. openapi.yaml 0.4.3. |
| **0.4.2** | 2026-12-01 | The Firebase BFF now generates the Appendix C rule suggestions (they were only in the mock). A rule whose suggestion staff marked done or dismissed is not re-suggested until its condition clears (§5.2). No schema change. |
| **0.4.1** | 2026-12-01 | Removed `POST /animals/{id}/explain-estimates` (§5.4a) and the **Explain these estimates** panel control. The optional language model now only drafts intake bios (§4.4a). openapi.yaml 0.4.1. |
| **0.4** | 2026-12-01 | Synced with the Firebase BFF. **Auth:** Firebase Authentication replaces the draft `POST /auth/login` / `logout` (removed with `INVALID_CREDENTIALS` and `TOO_MANY_ATTEMPTS`). **New (§3.3):** `POST /auth/register`, `GET /auth/session`, `GET /auth/workspaces`, `POST /auth/accept-invitation`, `POST /workspace/invitations`, `GET /workspace/members`, `DELETE /workspace/members/{uid}`. **Shared drafts (§4.1a):** `GET /intakes`, `GET`/`PUT /intakes/{id}`, `GET /intakes/{id}/photos`. **Photos:** `GET /photos/{id}` is replaced by signed, expiring `GET /media/{id}` links (§5.4). **Locking:** `revision` / `draftVersion` and `409 VERSION_CONFLICT` for workspace accounts. New error codes `OWNER_REQUIRED`, `INVITE_UNAVAILABLE`, `VERSION_CONFLICT`, `WORKSPACE_REQUIRED`. Local ports fixed (T12): frontend 3000, BFF 9000. Architecture and configuration (§2) describe the Gateway, Firestore and Cloud Storage. openapi.yaml 0.4.0. |
| **0.3 (rev. 10)** | 2026-12-01 | Two optional language features: an editable intake bio and a read-only explanation of Austin estimates. Adds an explicit text source, a workspace-bound proof for generated bios, and corresponding OpenAPI schemas (0.3.7-draft). |
| **0.3** | 2026-11-28 | Follows plan v2.1 — the prototype's pages and flows are kept and the API is shaped around them. **(1) Naming:** all JSON keys are now camelCase; enum *values* stay snake_case (e.g. `outside_model_window`). **(2) Errors:** unified as `{"error":{"code","message","fields"}}`; the BFF converts Austin `{"error",...}` and module-API `{"detail",...}` into this. **(3) Intake flow** uses the prototype's endpoints: `POST /intakes`, `/intakes/{id}/photos`, `/photos/rate`, `/estimate`, `/publish`. **(4) Dashboard:** `GET /dashboard/summary`, `GET /animals` (no tiers), `GET/PATCH /animals/{id}`, `POST /animals/{id}/photo`, suggestion endpoints. **(5) New:** `GET /models`, `GET /monitoring/{services,predictions,feedback}`, `GET/PUT /shelter`. **(6) Provenance:** every returned value carries `source` (`model` \| `rule` \| `staff` \| `template`). **(7) Rule tables** moved to the appendix. **(8) Removed:** v0.2's `POST /animals` (replaced by `/intakes/{id}/publish`), `DELETE …/photos/{id}` on animals, `POST /animals/{id}/rescore`, `GET /health` (replaced by `/monitoring/services`). Prediction statuses, Austin call rules and the `"__MISSING__"` convention are unchanged. |
| **0.3 (rev. 2)** | 2026-11-28 | After owner review and reconciliation with v0.1. **Restored** `GET /health` as BFF liveness (§7.0). **Auth:** none for MS4 local runs; Bearer per v0.1 later (§3). **Errors:** v0.1's UPPER_SNAKE codes (§3.1). **List** (v0.1): comma-separated filters, `pageSize` 6, `order` default `asc`, `pageCount`, list-level `openSuggestionCount`, out-of-range page → last page (§5.3). **Suggestions** (v0.1): PATCH returns `{suggestion, actionLog}`, optional `reason`, new `expectedStatus`, allowed transitions, 409 cases, feedback events (§5.5); `resolvedBy` distinguishes system auto-close. **Photo upload** (v0.1): returns `{photoId, photoUrl, photoScore}` (§5.4). **D2:** prefill only when `assessment.status == "candidate"` (§4.4); all 7 mapped breeds exist in the lgbm schema (Appendix B). **D3:** `missing_model_inputs_v1` added, `not_featured_v1` dropped (Appendix C). **Appendix A, D, F** approved. Metric keys carry their split (§8.1). |
| **0.3 (rev. 4)** | 2026-11-28 | Age group is a staff dropdown: `Animal.ageGroupSource`, `ageGroup` in publish `final` and in `PATCH` (§4.5, §5.2, §5.4). Age entered as one number + unit (Appendix D `age_days_v2`). Coat-color dropdown list (Appendix G). |
| **0.3 (rev. 9)** | 2026-11-30 | **Draft staff sign-in** (§3.3, T15): `POST /auth/login`, `POST /auth/logout`, error codes `INVALID_CREDENTIALS` and `TOO_MANY_ATTEMPTS`. Other endpoints still do not require auth in MS4. openapi.yaml 0.3.6-draft. |
| **0.3 (rev. 8)** | 2026-11-30 | Unchecking a suggestion (`done → open`) reverts the check: its `Completed` entry is removed from `actionHistory` and it no longer counts in `suggestionsActedThisWeek` (§5.5). No schema change. |
| **0.3 (rev. 7)** | 2026-11-29 | Checked against the frontend's real traffic (every call the UI makes, validated against openapi.yaml). Clarifications only, no field changes: `500 INTERNAL_ERROR` declared on every operation (§3.1); `/monitoring/feedback` rejects an unknown `window` with `400` (§7.3); the description's template id is `description_template_v1` (§3.2, §4.5); the Model Monitoring page no longer shows service health, so `/monitoring/services` is for operators (§7.1). openapi.yaml 0.3.5-draft. |
| **0.3 (rev. 6)** | 2026-11-28 | **Removed** `isFeaturedOnHomepage` from `Animal`, `AnimalSummary` and `PATCH /animals/{id}` (§5.2–§5.4). The prototype's "Feature on homepage" checkbox had no adopter-facing page behind it; adopter homepage recommendations are listed as future work (README next steps; optional feature 5 of the original project outline). openapi.yaml 0.3.4-draft. |
| **0.3 (rev. 5)** | 2026-11-28 | For the Model Monitoring status cards: `GET /animals` gains `predictionStatus` (filters on `predictions.adoption30d.status`) and `hasPhoto` (§5.3). Each `GET /monitoring/services` entry gains `latencyIncludesColdStart` (§7.1). openapi.yaml 0.3.3-draft. |
| **0.3 (rev. 3)** | 2026-11-28 | `PATCH /animals/{id}` also accepts `name` (and lists `intakeDate` / `isMixed`, already in openapi.yaml) for the frontend's Edit profile page (§5.4). |

---

## 1. Scope

| Output | Model | Served by | `source` |
|---|---|---|---|
| Probability of adoption in the next 30 days, given still in care on day *d* | `lgbm` (W&B `dgc7360k`) | Gateway `POST /api/predict/austin` | `model` |
| Median remaining stay **until any exit** (not until adoption), given still in care on day *d* | `cox_cs` (`M1.joblib` = W&B `jdimt3hz`) | Gateway `POST /api/predict/austin` | `model` |
| Photo score: photo/profile engagement, 1–100 — **not** adoption probability | Pawpularity `baseline_v1` (frozen EfficientNet-B0 + Ridge) | Gateway `POST /api/predict/pawpularity` | `model` |
| Breed candidates (top 3) + uncertainty assessment | `efficientnet_b3` (`oxford_b3_v1`) | Gateway `POST /api/predict/breed` | `model` |

**Out of scope (decided):** Adoption Speed. The BFF never calls `/predict/adoption-speed`.

**Populations:** Austin models — Austin Animal Center (US). Pawpularity — PetFinder.my (Malaysia). Breed — Oxford-IIIT Pet (37 breeds). These outputs are shown side by side and never combined.

## 2. Architecture

```text
Browser (React, nginx :3000) ──/api/v1──> FurCast BFF (FastAPI, :9000 on the host)
   │                                        ├──> Firebase Authentication  (verify ID token, check revocation)
   └── Firebase Auth sign-in                ├──> Firestore                (workspaces, intakes, animals, shelter)
       (email/password or Google)           ├──> Cloud Storage            (private photo bucket, furcast/ prefix)
                                            └──> Inference Gateway :8080  ──> breed, pawpularity, adoption-speed, austin
```

The browser never calls the model services or Google APIs other than Firebase sign-in. nginx in the frontend container proxies `/api/v1/` to the BFF, so the browser uses one origin and no CORS is needed. The BFF calls the Gateway with an 85 s timeout; a failed model call becomes `model_error` on the affected value (§3.1).

### 2.1 BFF configuration

Set in [`compose.firebase.yaml`](../../compose.firebase.yaml); `./furcast up` supplies every value, so no manual configuration is needed locally.

| Variable | Local default | Notes |
|---|---|---|
| `FURCAST_FIREBASE_PROJECT_ID` | `furcast-3ccfe` | Firebase project for Auth and Firestore |
| `FURCAST_GCS_BUCKET` | `ac215-furcast` | Private photo bucket; objects under `furcast/` |
| `FURCAST_GCS_PROJECT_ID` | `ac215-508611` | Bucket's project, when it differs from the Firebase project |
| `FURCAST_GATEWAY_URL` | `http://gateway:8080` | Inference Gateway (compose service name) |
| `FURCAST_MEDIA_SIGNING_KEY` | generated in `.furcast-local.env` | ≥ 32 characters; signs photo links and LLM description proofs |
| `GOOGLE_APPLICATION_CREDENTIALS` | the user's ADC file, mounted read-only | Identity for Firebase Admin, Firestore and Cloud Storage |
| `GOOGLE_CLOUD_QUOTA_PROJECT` | `furcast-3ccfe` | Bills Firebase calls to the Firebase project |
| `FURCAST_LLM_*` | disabled | Optional Vertex AI text features ([guide](staff_text_assistance.md)) |

Frontend build arguments: `VITE_API_BASE_URL=/api/v1`, `VITE_USE_MOCK=true|false` (MSW) and the public Firebase Web config (`VITE_FIREBASE_*`).

---

## 3. Conventions

| Topic | Rule |
|---|---|
| Base path | `/api/v1` |
| JSON keys | **camelCase**. Enum values are snake_case strings. |
| Calendar dates | `YYYY-MM-DD`, America/Chicago calendar date |
| Timestamps | ISO 8601 with offset, e.g. `2026-11-28T21:02:56Z` |
| Probabilities | Floats in [0, 1]; the frontend shows percentages |
| IDs | Opaque strings generated by the BFF |
| Unknown values | `null` in this API. Only the BFF converts to model markers (§6.2). |
| Authentication | `Authorization: Bearer <Firebase ID token>` on every endpoint except `GET /health` and `GET /media/{photoId}` (§3.3). Optional header `X-FurCast-Workspace: <workspaceId>` selects one of the caller's workspaces. Staff and workspace come from the token; request bodies never carry them. |
| Concurrency | Workspace accounts send `revision` (animals) or `version` / `draftVersion` (drafts); a stale value returns `409 VERSION_CONFLICT`. |

### 3.1 Errors

All non-2xx responses use v0.1's format, with an optional `fields`:

```json
{"error": {"code": "VALIDATION_ERROR", "message": "Invalid request.", "fields": ["final.predictionInput.ageDaysApprox"]}}
```

`code` is UPPER_SNAKE_CASE (v0.1 style) and specific to the resource:

| HTTP | `code` | When |
|---|---|---|
| 400 | `INVALID_PARAMETER` | Invalid query parameter, e.g. `sort` not allowed (v0.1) |
| 400 | `BAD_IMAGE` | Image bytes cannot be read |
| 401 | `UNAUTHORIZED` | Missing, expired, revoked or invalid ID token. The frontend signs the user out when it gets this. |
| 403 | `UNAUTHORIZED` | The token is valid but the email address is not verified |
| 403 | `WORKSPACE_REQUIRED` | The user has no workspace yet, or `X-FurCast-Workspace` names one they cannot access |
| 403 | `OWNER_REQUIRED` | A `/workspace/*` call by a non-owner |
| 404 | `ANIMAL_NOT_FOUND`, `SUGGESTION_NOT_FOUND`, `INTAKE_NOT_FOUND`, `PHOTO_NOT_FOUND` | Unknown ID, or a record outside the caller's workspace. An invalid or expired photo link also returns `PHOTO_NOT_FOUND`. |
| 404 | `INVITE_UNAVAILABLE` | Invitation code unknown, expired, used, or for a different email |
| 409 | `SUGGESTION_CONFLICT`, `INTAKE_ALREADY_PUBLISHED`, `ANIMAL_ALREADY_EXITED`, `VERSION_CONFLICT` | State conflict (§5.5) or a teammate saved first |
| 413 | `PAYLOAD_TOO_LARGE` | Image > 8 MiB or > 20,000,000 pixels |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | Image not JPEG/PNG |
| 422 | `VALIDATION_ERROR` | Body validation failed; `fields` lists dotted camelCase paths; values are not echoed |
| 500 | `INTERNAL_ERROR` | Unexpected BFF failure; no internal details. Any endpoint can return it. |
| 503 | `INTERNAL_ERROR` | Firebase Authentication could not be reached or refused the BFF's credentials ("Identity verification is temporarily unavailable"), or a workspace exceeded the pilot's 500-record limit |

Upstream mapping: Austin 422 `{"error","fields"}` and module-API 4xx `{"detail"}` indicate a BFF bug and become a `model_error` status on the affected value (§5), not an HTTP error. Module API 503/504, timeouts and connection errors also become `model_error`. FastAPI's default `{"detail": ...}` must be overridden with exception handlers.

### 3.3 Sign-in, workspaces and invitations

Staff sign in in the browser with Firebase Authentication (email and password, or Google) and must verify their email address. The frontend sends the Firebase ID token as `Authorization: Bearer <token>`; the BFF verifies it with the Firebase Admin SDK, including revocation. There is no BFF login or logout endpoint: signing out is a Firebase client call.

Each organization is a **workspace** whose ID is the owner's Firebase UID. Records (intakes, animals, shelter profile) live under that workspace in Firestore, so staff of one organization never see another's data. Accounts with the legacy `staff: true` custom claim use the shared `legacy` workspace.

| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/api/v1/auth/register` | `{"organizationName"}` (1–120 chars) | `204`. Creates a workspace owned by the caller. `403` if the email is unverified. |
| GET | `/api/v1/auth/session` | — | `200 {"name", "role": "Owner"\|"Staff", "workspaceId", "organizationName"}`. `403 WORKSPACE_REQUIRED` before registering or joining. |
| GET | `/api/v1/auth/workspaces` | — | `200 [{"id", "name"}]`, every workspace the caller owns or belongs to |
| POST | `/api/v1/workspace/invitations` | `{"email"}` | Owner only. `201 {"workspaceId", "code", "expiresAt"}`; single use, valid 7 days. The frontend turns these into an `/invite` link. |
| POST | `/api/v1/auth/accept-invitation` | `{"workspaceId", "code"}` | `204`. The caller's verified email must match the invitation; else `404 INVITE_UNAVAILABLE`. Joins as `Staff`. |
| GET | `/api/v1/workspace/members` | — | Owner only. `200 [{"uid", "email", "role": "Staff"}]` |
| DELETE | `/api/v1/workspace/members/{uid}` | — | Owner only. `204`. The owner cannot remove themselves (`422`). |

- `staff.name` in `actionHistory`, `updatedBy` and feedback events is the Firebase display name, or the email address.
- Mock mode: any well-formed email with a non-empty password signs in as "Jessica Martinez, Staff Intake Lead"; MSW answers the endpoints above.

### 3.2 Provenance: `source` on every value

Every value the UI displays comes with a `SourceInfo` object, which the frontend shows in a small source badge:

```json
{"source": "model", "model": "lgbm", "modelVersion": "dgc7360k", "population": "austin_animal_center", "computedAt": "2026-11-28T21:02:56Z", "ruleId": null}
```

| `source` | Meaning | Required fields |
|---|---|---|
| `model` | Output of a real model | `model`, `modelVersion`, `population`, `computedAt` |
| `rule` | Deterministic rule or calculation (Appendix A–F); may be based on a model output | `ruleId` (e.g. `oxford_species_v1`); `basedOn` optional |
| `staff` | Entered or changed by staff | `updatedAt` optional |
| `llm` | Staff-facing text assembled with provider-selected wording; never a numeric prediction | For saved descriptions: `source` and `updatedAt`; the provenance proof itself is not part of the published record. |
| `template` | Text filled from a template | `ruleId` = template id (`description_template_v1` for the profile description; `photo_tips_v1` for photo tips) |

`population` values: `austin_animal_center`, `petfinder_my`, `oxford_iiit_pet`.

---

## 4. Intake flow (New Intake page)

Paths follow the prototype (`src/services/intakeAi.ts`, `src/lib/modelFeedback.ts`). Before publishing, staff can generate or regenerate the description using §4.4a; no saved intake is needed. Mock mode uses a template locally.

```text
POST /intakes ─> POST /intakes/{id}/photos ─> POST /intakes/{id}/photos/rate ─> POST /intakes/{id}/estimate ─> POST /intakes/{id}/publish
   (draft)        (upload, multipart)            (Pawpularity per photo)          (breed on cover photo)          (Austin models; creates the animal)
```

### 4.1 `POST /api/v1/intakes`

Creates an empty server-side intake draft. Request body: `{}`.

`201`:

```json
{"intakeId": "in_0001", "createdAt": "2026-11-28T20:00:00Z", "status": "draft"}
```

### 4.1a Shared drafts (Save Draft)

Workspace accounts can save an unpublished intake and let a teammate continue it.

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/v1/intakes` | — | `200 [{"intakeId", "name", "updatedAt", "updatedBy"}]`, unpublished drafts, most recent first |
| GET | `/api/v1/intakes/{intakeId}` | — | `200 {"version", "fields", "photos"}`; `409 INTAKE_ALREADY_PUBLISHED` once published |
| PUT | `/api/v1/intakes/{intakeId}` | `{"version", "fields"}` | `200 {"version"}` (incremented). `409 VERSION_CONFLICT` if a teammate saved since `version`. `fields` is the form state: `profile`, `attributes`, `description`, `templateDescription`, `generatedDescriptionSource`, `descriptionProof`, `completedStep` (0–4), `coverPhotoId`. A `generatedDescriptionSource` of `llm` must carry a valid `descriptionProof`. |
| GET | `/api/v1/intakes/{intakeId}/photos` | — | `200 {"photos": [...]}`, as in §4.2, with fresh photo links |

Publishing a shared draft sends `draftVersion` (§4.5); a stale value returns `409 VERSION_CONFLICT`.

### 4.2 `POST /api/v1/intakes/{intakeId}/photos`

`multipart/form-data`, field `files` (one or more). Each file must be JPEG/PNG, ≤ 8 MiB and ≤ 20 MP (the module-API limits). The BFF validates every file before storing any of them.

`201`:

```json
{"photos": [{"photoId": "ph_01", "fileName": "luna1.jpg", "url": "/api/v1/media/3f2a…?expires=1764360060&sig=9c1e…", "contentType": "image/jpeg", "uploadedAt": "2026-11-28T20:01:00Z"}]}
```

`DELETE /api/v1/intakes/{intakeId}/photos/{photoId}` → `204` (the prototype lets staff remove a photo).

### 4.3 `POST /api/v1/intakes/{intakeId}/photos/rate`

Runs Pawpularity on each photo, one at a time. **Timeout: 150 s per photo**; the frontend shows progress ("Analyzing photos… up to about 2 minutes").

Request: `{"photoIds": ["ph_01", "ph_02"]}`. If omitted, all unrated photos are rated.

`200`:

```json
{
  "ratings": {
    "ph_01": {
      "status": "ok",
      "displayScore": 41.17948804694,
      "rawScore": 41.17948804694,
      "meaning": "Estimated photo/profile engagement; not adoption probability.",
      "reason": null,
      "sourceInfo": {"source": "model", "model": "pawpularity_baseline_v1", "modelVersion": "baseline_v1", "population": "petfinder_my", "computedAt": "2026-11-28T20:02:10Z", "ruleId": null}
    },
    "ph_02": {
      "status": "model_error", "displayScore": null, "rawScore": null, "meaning": null, "reason": "timeout",
      "sourceInfo": {"source": "model", "model": "pawpularity_baseline_v1", "modelVersion": "baseline_v1", "population": "petfinder_my", "computedAt": null, "ruleId": null}
    }
  },
  "suggestedCoverId": "ph_01",
  "suggestedCoverSource": {"source": "rule", "ruleId": "cover_highest_photo_score_v1", "basedOn": "ratings.*.displayScore"}
}
```

- Field mapping: `displayScore` ← module `display_score_1_100`, `rawScore` ← `pawpularity_prediction_raw`, `meaning` ← `meaning` (copied as is). The `ph_01` values are the real MS2 CLI output (`docs/evidence/ms2/pawpularity-20261022/logs/prediction-success.log`).
- `suggestedCoverId` is the photo with the highest `displayScore` among `ok` ratings. It is `null` if none are ok. Ties go to the earliest upload.
- **No issue tags** (too dark, blurry, etc.) are returned (decision D1).
- Photo tips are generic text kept in the frontend config (Appendix E). They are never presented as a judgment about a specific photo.

### 4.4 `POST /api/v1/intakes/{intakeId}/estimate`

Runs the breed model on the cover photo. **Timeout: 150 s.**

Request: `{"coverPhotoId": "ph_01"}`

`200`:

```json
{
  "breedModel": {
    "status": "ok",
    "reason": null,
    "photoId": "ph_01",
    "predictions": [
      {"breed": "Maine_Coon", "probability": 0.790773332118988},
      {"breed": "Bengal", "probability": 0.10156187415122986},
      {"breed": "Ragdoll", "probability": 0.015961628407239914}
    ],
    "assessment": {
      "status": "candidate", "isUncertain": false, "requiresHumanReview": false, "displayLabel": null,
      "reasonCodes": [], "top1Probability": 0.790773332118988, "top1Margin": 0.6892114579677582,
      "policy": {"version": "breed-uncertainty-v1", "minTop1Probability": 0.65, "minTop1Margin": 0.2}
    },
    "datasetVersion": "oxford_clean_split_v1",
    "sourceInfo": {"source": "model", "model": "efficientnet_b3", "modelVersion": "oxford_b3_v1", "population": "oxford_iiit_pet", "computedAt": "2026-11-28T20:03:00Z", "ruleId": null}
  },
  "speciesFromBreed": {"value": "Cat", "sourceInfo": {"source": "rule", "ruleId": "oxford_species_v1", "basedOn": "breedModel.predictions[0].breed"}},
  "austinBreedSuggestion": null
}
```

- The `predictions` above are a **real** model output: image 1 of the external evaluation set, `docs/reports/breed_identification/external_commons_v1/predictions.json`. The `assessment` values are computed from them using the code's own rule.
- `assessment` is the module API's `assessment`, unchanged apart from camelCase keys.
- `speciesFromBreed` comes from Appendix A, using the top-1 class. No confidence is returned or displayed.
- `austinBreedSuggestion` comes from the Appendix B map, e.g. `{"value": "American Pit Bull Terrier", "prefill": true, "sourceInfo": {"source": "rule", "ruleId": "oxford_to_austin_breed_v1", …}}`. It is `null` when the top-1 class has no mapping (e.g. `Maine_Coon` above).
- `prefill` is true **only when `assessment.status == "candidate"`**. When the status is `uncertain`, the frontend shows the mapped value as a hint and does not fill in `breedAtIntake`.
- If `breedModel.status` is `model_error`, then `speciesFromBreed.value` and `austinBreedSuggestion` are both `null`.

### 4.4a `POST /api/v1/intakes/description-draft`

Used by **Save & draft description** and **Regenerate**. The frontend submits the current form, including unsaved edits; the BFF does not publish or update an intake. In live mode use the signed-in staff member's Firebase ID token; the optional `X-FurCast-Workspace` header selects an authorized workspace. Authentication and workspace errors remain errors, not generated content.

```json
{"profile":{"name":"Buddy"},"attributes":{"species":"Dog","breedAtIntake":"Boxer"},"ageGroup":"Adult"}
```

Only `profile.name` is required. Other allowed profile fields are `sexAtIntake`, `spayedNeutered`, `vaccination`, `goodWithKids`, `goodWithDogs`, `goodWithCats`, `specialNeeds` and `behaviorNotes`. The optional `attributes` contains only `species`, `breedAtIntake`, `isMixed` and `colorAtIntake`. Intake dates, intake type and condition, photos, IDs and predictions are not inputs; any other field returns `422`.

When Vertex is enabled, the BFF sends Gemini a JSON of the known values (unknowns left out), with the writing rules in a separate system instruction: use only the given facts, treat notes as data, never repeat contact details. It accepts one paragraph of at most 900 characters that names the animal and contains no email, URL or phone number; otherwise it returns the template. Staff review the draft before publishing; the provider cannot publish.

`200` returns `{description, source:"llm", descriptionProof}` after a valid provider response, or `{description, source:"template"}` when generation is disabled, unavailable, or rejected. The proof is an opaque string issued by the BFF; clients should never generate it. Mock mode uses no provider and does not issue proofs. In saved workspace drafts, `fields.templateDescription` retains the last generated wording for comparison (historical field name); `fields.generatedDescriptionSource` identifies its origin. If that anchor is labeled `llm`, keep `fields.descriptionProof` with it; the BFF rejects a mismatched anchor with `422`. Staff-editable `fields.description` may differ from the anchor.

### 4.5 `POST /api/v1/intakes/{intakeId}/publish`

The body is the prototype's `buildIntakeSubmission()`, updated:

```json
{
  "intakeId": "in_0001",
  "submittedAt": "2026-11-28T20:10:00Z",
  "ai": {
    "suggestedCoverId": "ph_01",
    "breedModelPhotoId": "ph_01",
    "speciesFromBreed": "Dog",
    "austinBreedSuggestion": "American Pit Bull Terrier",
    "austinBreedPrefilled": true,
    "isUncertain": false
  },
  "final": {
    "coverPhotoId": "ph_01",
    "intakeDate": "2026-11-14",
    "predictionInput": {
      "species": "Dog", "intakeType": "Stray", "intakeCondition": null, "sexAtIntake": "Male",
      "breedAtIntake": "American Pit Bull Terrier", "colorAtIntake": "White", "ageDaysApprox": 730
    },
    "isMixed": false,
    "ageGroup": null,
    "profile": {
      "name": "Rex", "spayedNeutered": true, "vaccination": "fully",
      "goodWithKids": "yes", "goodWithDogs": "unknown", "goodWithCats": "unknown",
      "specialNeeds": "", "behaviorNotes": "Playful, walks well on a leash."
    },
    "description": "Meet Rex! He is a friendly adult American Pit Bull Terrier.",
    "descriptionSource": "template"
  },
  "edits": [
    {"field": "breed", "model": "breed_identification", "aiValue": "American Pit Bull Terrier", "finalValue": "American Staffordshire Terrier"}
  ]
}
```

- `final.predictionInput` maps 1:1 to Austin `PredictionInput` (§6.1).
- `spayedNeutered` is stored but **not** sent to the model.
- `final.ageGroup` is the staff-chosen age group, or null to derive it from `ageDaysApprox` (Appendix D).
- `edits` covers only `coverPhoto`, `species`, `breed` and `isMixed`.
- A `breed` edit is logged when `austinBreedSuggestion` exists (prefilled or only shown as a hint) and the final `breedAtIntake` differs from it.
- Each edit is also stored as a feedback event (§5.5).
- To publish an unchanged LLM draft, set `final.descriptionSource="llm"` and send its `final.descriptionProof`. The BFF verifies the exact draft text in its authorized scope. Use `staff` for staff edits and `template` for unchanged template output. An unverified LLM claim is stored as staff; the proof is never displayed in the public description.

Validation (422):
- `profile.name` is non-empty.
- `intakeDate` is a valid date and not after today in Chicago.
- `species` ∈ {Dog, Cat}.
- `sexAtIntake` ∈ {Female, Male, Unknown} or null.
- `ageDaysApprox` is finite and ≥ 0, or null.
- Text fields are ≤ 100 characters. Unknown fields are rejected.

Behaviour:
1. Create the animal.
2. If 0 ≤ *d* ≤ 60, call Austin once, synchronously (§6).
3. Generate rule suggestions (Appendix C).
4. Log "Profile published".
5. Mark the intake `published`. Publishing it again returns `409`.

`201` → `Animal` (§5.2), including `predictions`.

---

## 5. Dashboard

### 5.1 `GET /api/v1/dashboard/summary`

```json
{
  "date": "2026-11-28",
  "availableForAdoption": 64,
  "suggestionsActedThisWeek": 9,
  "models": [
    {"key": "adoption30d", "model": "lgbm", "modelVersion": "dgc7360k"},
    {"key": "remainingStay", "model": "cox_cs", "modelVersion": "jdimt3hz"},
    {"key": "photoScore", "model": "pawpularity_baseline_v1", "modelVersion": "baseline_v1"},
    {"key": "breed", "model": "efficientnet_b3", "modelVersion": "oxford_b3_v1"}
  ],
  "latestPredictionAt": "2026-11-28T06:00:12Z"
}
```

- Counts cover **all** animals at the shelter and ignore table filters (v0.1).
- `availableForAdoption` is the number of animals with status `in_care`.
- `suggestionsActedThisWeek` counts suggestions set to `done` or `dismissed` since Monday 00:00 America/Chicago and not unchecked since (§5.5).
- Removed from the prototype: `attentionNeeded`, `prioritiesToday`, `modelVersion` (replaced by `models`), `suggestionsUpdatedAt` (replaced by `latestPredictionAt`).

### 5.2 Resources

**`PredictionStatus`** (unchanged from v0.2): `ok | not_available | outside_model_window | no_photo | model_error`.

| Status | When | Value fields |
|---|---|---|
| `ok` | Current result | filled |
| `not_available` | Not scored (e.g. animal exited); `reason` says why | last values, or null |
| `outside_model_window` | Austin only: `daysInShelter > 60`; Cloud Run is not called | null |
| `no_photo` | Photo score / breed when there is no photo | null |
| `model_error` | Latest attempt failed | last successful values (with their `computedAt`), or null |

**`Predictions`**

```text
predictions: {
  computedForDate, daysInShelter,
  adoption30d:   { status, reason, pAdoptNext30, horizonDays, daysInShelter, sourceInfo }
  remainingStay: { status, reason, statistic:"median", endpoint:"any_exit", estimatedDays,
                   exceedsPredictionWindow, lowerBoundDays, daysInShelter, sourceInfo }
  photoScore:    { status, reason, photoId, displayScore, rawScore, meaning, sourceInfo }   # cover photo
  breed:         { status, reason, photoId, predictions, assessment, datasetVersion, sourceInfo }  # from intake /estimate
}
```

`daysInShelter` inside a sub-object is the day *d* those values were computed for. When the median is beyond the 90-day grid, `exceedsPredictionWindow` is true, `estimatedDays` is null and `lowerBoundDays` = 90 − *d*; the UI shows "≥ N days".

**`Animal`** (`GET /animals/{id}`)

| Field | Type | `source` | Notes |
|---|---|---|---|
| `id` | string | — | Prototype name kept |
| `episodeId` | string | — | Sent to Austin as `episode_id` |
| `name` | string | staff | |
| `status` | `in_care` \| `exited` | staff | |
| `intakeDate`, `exitDate` | date, date \| null | staff | |
| `daysInShelter` | int ≥ 0 | rule | Chicago calendar days since intake (to `exitDate` if exited); not capped |
| `intakeMonth` | 1–12 | rule | Month of `intakeDate` |
| `predictionInput` | object | staff | §6.1 |
| `species` | `Dog` \| `Cat` | staff | Same as `predictionInput.species`; prototype name kept |
| `breed` | string \| null | staff | Same as `predictionInput.breedAtIntake` |
| `isMixed` | bool | staff | |
| `ageGroup` | `Puppy`\|`Kitten`\|`Young`\|`Adult`\|`Senior`\|null | staff \| rule | Chosen by staff (dropdown); if not chosen, derived from `ageDaysApprox` + elapsed days (Appendix D). Display and filtering only; never a model input. |
| `ageGroupSource` | `staff` \| `rule` \| null | — | Where `ageGroup` came from |
| `profile` | object | staff | `spayedNeutered`, `vaccination`, `goodWithKids/Dogs/Cats`, `specialNeeds`, `behaviorNotes` |
| `description` | `{text, sourceInfo}` | llm \| template \| staff | |
| `photos` | `[{photoId, url, uploadedAt, photoScore}]` | | `photoScore` as in `Predictions` |
| `coverPhotoId`, `photoUrl` | string \| null | staff | `photoUrl` = cover URL (prototype name kept) |
| `predictions` | `Predictions` | model | |
| `suggestions` | `Suggestion[]` | rule \| staff | |
| `actionHistory` | `[{id, description, staff, date}]` | staff | Sorted oldest first, at most the 20 most recent entries (v0.1). `date` is an ISO date, as in v0.1. |
| `createdAt`, `updatedAt` | timestamp | | |

Removed from the prototype: `priorityTier`, `estimatedRemainingDays`, `photoScore` (now `predictions.photoScore`) and `photoFeedback`.

**`Suggestion`**

```json
{"id": "s-1", "message": "Another photo scored higher than the current cover.", "actionLabel": "Change cover", "status": "open",
 "resolvedBy": null, "sourceInfo": {"source": "rule", "ruleId": "cover_not_highest_v1"}, "createdAt": "2026-11-28T20:10:00Z"}
```

- `status`: `open | done | dismissed`. All statuses are returned; the frontend decides what to show (v0.1).
- Rule-generated suggestions come from Appendix C. The BFF re-evaluates the rules when data or predictions change:
  - If a condition holds and there is no open suggestion for that rule, it adds one, unless staff marked that rule's suggestion `done` or `dismissed` while the condition still holds (the rule stays quiet until the condition clears; unchecking a `done` lifts this).
  - If an `open` rule suggestion's condition no longer holds, it sets `status: "done"` and `resolvedBy: "system"`, and writes no action log.
  - Rule suggestion IDs are `rule-{ruleId}-{n}`, derived from the record, so records saved before the rules existed show the same suggestions on read as after their next write.
- When staff change a suggestion, `resolvedBy` becomes `"staff"`. The monitoring feedback (§7.3) counts only staff-resolved changes.

### 5.3 `GET /api/v1/animals`

| Param | Values | Default |
|---|---|---|
| `status` | `in_care` \| `exited` \| `all` | `in_care` |
| `search` | Fuzzy match on name, id or breed, case-insensitive | — |
| `species` | Comma-separated, e.g. `Dog,Cat` (v0.1) | all |
| `ageGroup` | Comma-separated Appendix D groups, e.g. `Adult,Senior` | all |
| `predictionStatus` | Comma-separated statuses of `predictions.adoption30d`, e.g. `outside_model_window,model_error` (rev. 5; used by the Monitoring status cards) | all |
| `hasPhoto` | `true` (at least one photo) \| `false` (no photo) (rev. 5) | all |
| `sort` | `name` \| `daysInShelter` \| `pAdoptNext30` \| `remainingStay` \| `photoScore` | omitted → `daysInShelter` descending |
| `order` | `asc` \| `desc` | `asc` (v0.1); applies only when `sort` is given |
| `page` | int ≥ 1 | 1 |
| `pageSize` | int 1–100 | 6 (v0.1, the prototype's page size) |

Sorting rules:
- Rows with a null value go last in both directions.
- `remainingStay` sorts by `estimatedDays`, or by `lowerBoundDays` when the median exceeds the window. A lower bound ranks after an equal exact estimate.
- Invalid values return `400 INVALID_PARAMETER`.
- If `page` is past the last page, the BFF returns the last page and sets `page` to it (v0.1).

There is no `tier` parameter.

`200`:

```json
{"items": [AnimalSummary], "total": 5, "page": 1, "pageSize": 6, "pageCount": 1, "openSuggestionCount": 9, "asOfDate": "2026-11-28"}
```

- `total` is the count after filtering.
- `openSuggestionCount` is the number of `open` suggestions across all animals matching the current filters, not just the current page (v0.1; used in the info banner).
- `AnimalSummary` = `id, name, species, breed, ageGroup, daysInShelter, photoUrl, predictions{adoption30d, remainingStay, photoScore}`.

### 5.4 Other animal endpoints

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/v1/animals/{id}` | — | `200 Animal` |
| PATCH | `/api/v1/animals/{id}` | Any of `name`, `intakeDate`, `coverPhotoId`, `status:"exited"`+`exitDate`, `predictionInput` (partial), `isMixed`, `ageGroup` (staff choice; null = derive again), `profile` (partial), `description: {text, source?, descriptionProof?}` (source defaults to `staff`; pass the proof to claim new unchanged LLM wording) | `200 Animal`. Changing `predictionInput` or `intakeDate` triggers an Austin recompute. Each change adds an `actionHistory` entry. |
| POST | `/api/v1/animals/{id}/photo` | multipart `file` | `200 {"photoId", "photoUrl", "photoScore"}`: the v0.1 shape, minus `photoFeedback` (decision D1). Adds the photo, runs Pawpularity (≤ 150 s) and re-evaluates the rule suggestions. The cover is unchanged unless the animal has none; the frontend re-fetches `GET /animals/{id}` for suggestion changes. If the call is made async (T5): return `202` with `photoScore.status` `not_available` and reason `pending` (v0.1). |
| DELETE | `/api/v1/animals/{id}/photos/{photoId}` | query `revision` (workspace accounts) | `200 {"coverPhotoId", "revision"?}`. Removes the photo from the profile and storage (Edit profile page). If it was the cover, the highest-scoring remaining photo becomes the cover and Pawpularity + breed run on it; with no photos left the cover is `null`. `404 PHOTO_NOT_FOUND`, `409 VERSION_CONFLICT` / `ANIMAL_ALREADY_EXITED`. Re-adds the v0.2 delete, which v0.3 had dropped. |
| POST | `/api/v1/animals/{id}/suggestions` | `{"message", "actionLabel"?}` | `201 {"suggestion", "actionLog"}` with `source: "staff"` |
| PATCH | `/api/v1/animals/{id}/suggestions/{sid}` | `{"status", "reason"?, "expectedStatus"?}` | `200 {"suggestion", "actionLog"}` (v0.1). `actionLog` is `null` when re-opening (unchecking). `409` cases are in §5.5. |

`photoUrl` in the photo response is the new photo's URL. `POST …/photo` takes query `revision` for workspace accounts and also returns the new `revision`.

Photos are stored in the private Cloud Storage bucket. Every photo URL in a response is a signed link, `GET /api/v1/media/{photoId}?expires=…&sig=…`, valid for up to 10 minutes and usable in an `<img>` tag without the Bearer token. An invalid or expired link returns `404 PHOTO_NOT_FOUND`; re-fetch the record for a fresh link.

### 5.5 Suggestion state changes, conflicts and feedback events (from v0.1)

**PATCH request** (v0.1, plus `expectedStatus`):

| Field | Required | Notes |
|---|---|---|
| `status` | yes | `open` (uncheck) \| `done` (mark complete) \| `dismissed` |
| `reason` | no | Free-text dismiss reason; the prototype doesn't collect it yet. Whether it becomes a required dropdown is open (v0.1 question 4). |
| `expectedStatus` | no | The status the client last saw. If it doesn't match the stored status, the BFF returns `409` without changing anything. |

**Allowed transitions** (match the prototype UI):
- `open → done`
- `done → open`
- `open → dismissed`

Anything else returns `409 SUGGESTION_CONFLICT`. That includes changing a suggestion already dismissed (by anyone) and changing one the BFF closed itself (`resolvedBy: "system"`). The 409 body includes the current suggestion, so the UI can refresh it:

```json
{"error": {"code": "SUGGESTION_CONFLICT", "message": "This suggestion was already dismissed."},
 "suggestion": {"id": "s-1", "message": "Another photo scored higher than the current cover.", "actionLabel": "Change cover",
                "status": "dismissed", "resolvedBy": "staff", "sourceInfo": {"source": "rule", "ruleId": "cover_not_highest_v1"},
                "createdAt": "2026-11-28T20:10:00Z"}}
```

Other `409` cases:
- `INTAKE_ALREADY_PUBLISHED`: changing or publishing an intake that is already published.
- `ANIMAL_ALREADY_EXITED`: `PATCH status: "exited"` on an animal that has already exited.

**Side effects of a successful PATCH** (v0.1):
1. Update the suggestion's `status` and set `resolvedBy: "staff"` (`null` for `open`).
2. For `done` or `dismissed`, add an `actionHistory` entry (e.g. `Suggestion dismissed: "already in progress"`) and return it as `actionLog`.
3. For `done → open` (staff uncheck the box), **revert** the check: remove the `Completed: …` entry that the `done` added from `actionHistory`, undo its effect (for `confirm_breed_v1`, the breed is no longer confirmed), and return `actionLog: null`. The BFF keeps the link from a suggestion to its entry internally; `ActionLog` has no new field.
4. Write a **feedback event** (also for `done → open`, so the history of changes is kept for retraining). `suggestionsActedThisWeek` (§5.1) counts suggestions whose **latest** status change this week is `done` or `dismissed`, so a check that was undone does not count.

**Feedback events.** The BFF stores these internally; there is no public endpoint for them. They feed `/monitoring/feedback` and future retraining.

| Field | Notes |
|---|---|
| `eventType` | `suggestion_status` (PATCH), `intake_edit` (each `edits[]` item at publish), `breed_confirmed` |
| `animalId`, `suggestionId` | `suggestionId` only for `suggestion_status` |
| `status`, `reason` | For `suggestion_status` |
| `field`, `aiValue`, `finalValue` | For `intake_edit` |
| `staffId` | The signed-in staff member, from the Firebase ID token |
| `suggestionSource`, `ruleId` | Whether the suggestion was rule- or staff-made |
| `modelVersion` | Versions of the models whose outputs the rule or edit used (e.g. `oxford_b3_v1` for breed); `null` for staff suggestions |
| `timestamp` | ISO 8601 |

---

## 6. Calling the model services

### 6.1 `predictionInput` → Austin `PredictionInput`

| `predictionInput` (camelCase) | → Austin field | BFF transformation |
|---|---|---|
| — | `episode_id` | `animal.episodeId` |
| `species` (`Dog`\|`Cat`) | `species` | as is |
| `intakeType` | `intake_type` | null → `"__MISSING__"` |
| `intakeCondition` | `intake_condition` | null → `"__MISSING__"` |
| `sexAtIntake` (`Female`\|`Male`\|`Unknown`\|null) | `sex_at_intake` | null → `"__MISSING__"` |
| `breedAtIntake` | `breed_at_intake` | null → `"__MISSING__"` |
| `colorAtIntake` | `color_at_intake` | null → `"__MISSING__"` |
| `ageDaysApprox` (≥ 0 \| null) | `age_days_approx` | as is (null stays null) |
| (`intakeDate`) | `intake_month` | month in Chicago, int |
| (`intakeDate`) | `days_in_shelter` | Chicago calendar days; only called when 0 ≤ d ≤ 60 |

**Why `"__MISSING__"` (decided).** The data processor writes missing categoricals as `"__MISSING__"`. The served Cox preprocessor imputes `NaN` with the most frequent value instead. A local check on 2026-11-28 showed `null` would silently become species `Cat`, breed `Domestic Shorthair`, color `Black`, etc. The `lgbm` preprocessor is not available locally (T8).

Dropdown values come from `results/austin_los/austin_current_competing/feature_names.json`:
- `intakeType` (10): ACO - Impound, ACO - Owner Surrender, Abandoned, Agency, Ambulance, Community Animal - Program, Owner Surrender, Returns, Shelter Offspring, Stray.
- `intakeCondition` (4): Injured, Neonate, Normal, Sick.
- `sexAtIntake` (3): Female, Male, Unknown.
- `breedAtIntake` (28) and `colorAtIntake` (31): searchable dropdowns that also allow free text.

**lgbm vocabulary** (`gs://ac215-furcast/models/austin_los/lgbm/dgc7360k/schema.json`, read-only, 2026-11-28; 90 feature names, combined current + legacy data). It contains every Cox category above, plus:
- `intake_type`: `Other`
- `intake_condition`: `Unknown`; it also has `__MISSING__`, as Cox does
- `breed_at_intake`: `Unknown`
- `color_at_intake`: `Unknown`

Cox has no `Unknown` for condition, breed or color, so it encodes them as infrequent. Whether the dropdowns offer these values is T14. Whether "unknown" should be sent as `"__MISSING__"` or `"Unknown"` for lgbm is T8.

### 6.2 Austin rules (unchanged from v0.2)

- Use `POST /predict` (both outputs in one call). Send `Content-Type: application/json` and `Content-Length`.
- Do not call when `status = exited` or `daysInShelter > 60` (return `outside_model_window`).
- **At most one in-flight Austin request** (process-wide semaphore of 1). No load tests.
- Cache per animal by `(episodeId, d, hash of inputs)`. Recompute only when:
  - the Chicago day changes,
  - `predictionInput` or `intakeDate` changes, or
  - an intake is published.
- `GET` endpoints never block on model calls. They return the cached values and queue a background refresh (alternative: a nightly job; T4).
- 429/503/timeout: retry once after ≥ 5 s, then `model_error`, keeping the last values.

### 6.3 Module API

- Multipart field `file`, one image per request.
- At most one in-flight module-API request in total.
- Per-request timeout `MODULE_API_TIMEOUT_SECONDS` = 150.
- `GET /health` on the module API means "process alive" only.
- Convert the response keys to camelCase. Drop `model_sha256` from responses (it may be stored).

---

## 7. Health and monitoring

### 7.0 `GET /api/v1/health` — BFF liveness

The BFF's own liveness check, used by the compose `healthcheck`. It does **not** call any dependency (so it never wakes Cloud Run) and is separate from `/monitoring/services`.

`200`:

```json
{"status": "ok", "time": "2026-11-28T21:05:00Z", "version": "0.3.0"}
```

### 7.1 `GET /api/v1/monitoring/services` (operators; not shown in the frontend since rev. 7)

The BFF checks each dependency's `/health` one after another and caches the result for 5 minutes (Appendix F). Each check of Cloud Run can wake an instance (cold start 30.6 s).

```json
{
  "checkedAt": "2026-11-28T21:02:56Z",
  "services": [
    {"key": "austin", "name": "Austin model API (Cloud Run)", "status": "up", "httpStatus": 200, "latencyMs": 30618, "latencyIncludesColdStart": true,
     "healthMeaning": "models_loaded", "detail": "Reports ready only after the startup sample prediction"},
    {"key": "moduleApi", "name": "Module API (breed, pawpularity)", "status": "up", "httpStatus": 200, "latencyMs": 12, "latencyIncludesColdStart": false,
     "healthMeaning": "process_alive", "detail": "Liveness only; models load per request"},
    {"key": "bff", "name": "FurCast BFF", "status": "up", "httpStatus": 200, "latencyMs": 0, "latencyIncludesColdStart": false, "healthMeaning": "process_alive", "detail": null}
  ]
}
```

- `status`: `up | down | unknown`.
- `latencyIncludesColdStart` (rev. 5): `true` when `latencyMs` may include a Cloud Run cold start (Austin); the frontend shows "includes cold start" next to it.
- `healthMeaning`: `models_loaded` (Austin `/health` reports ready only after a sample prediction succeeds) or `process_alive`.
- The Austin values above (200, 30,618 ms) come from the 2026-11-28 smoke test.

### 7.2 `GET /api/v1/monitoring/predictions`

The prediction distribution for animals currently in care. It returns binned counts only, never per-animal data. It is **not** drift: nothing is compared with training data.

```json
{
  "asOf": "2026-11-28",
  "inCare": 3,
  "statusCounts": {
    "adoption30d":   {"ok": 2, "not_available": 0, "outside_model_window": 1, "no_photo": 0, "model_error": 0},
    "remainingStay": {"ok": 2, "not_available": 0, "outside_model_window": 1, "no_photo": 0, "model_error": 0},
    "photoScore":    {"ok": 1, "not_available": 0, "outside_model_window": 0, "no_photo": 2, "model_error": 0}
  },
  "histograms": {
    "pAdoptNext30":      {"binEdges": [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "counts": [0, 0, 2, 0, 0, 0, 0, 0, 0, 0]},
    "remainingStayDays": {"binEdges": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90], "counts": [0, 0, 1, 0, 1, 0, 0, 0, 0], "lowerBoundOnly": 0},
    "photoScore":        {"binEdges": [1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100], "counts": [0, 0, 0, 0, 1, 0, 0, 0, 0, 0]}
  }
}
```

- Shape only. The counts above correspond to three hypothetical animals: the README §2.4 results at d = 0 and d = 14, plus one animal at d > 60.
- Bins are left-closed; the last bin is closed.
- `lowerBoundOnly` counts medians beyond the window, which have no exact value.
- Bin edges follow Appendix F.

### 7.3 `GET /api/v1/monitoring/feedback`

Query `window` = `all_time` (default) | `recent`; any other value → `400 INVALID_PARAMETER`.

Computed from publish `edits` and suggestion history, for all time and for the last 30 days (Appendix F).

```json
{
  "window": "all_time",
  "publishedIntakes": 0,
  "edits": {
    "breed":      {"edited": 0, "total": 0, "rate": null},
    "species":    {"edited": 0, "total": 0, "rate": null},
    "isMixed":    {"edited": 0, "total": 0, "rate": null},
    "coverPhoto": {"edited": 0, "total": 0, "rate": null}
  },
  "suggestions": {
    "rule":  {"done": 0, "dismissed": 0, "open": 0},
    "staff": {"done": 0, "dismissed": 0, "open": 0}
  }
}
```

- Computed from feedback events (§5.5).
- `total` counts intakes where the AI value existed (e.g. the breed model returned `ok`).
- `rate` is null when `total` is 0.
- Suggestion counts include staff-resolved changes only (not `resolvedBy: "system"`).
- Query `?window=all_time|recent`.

---

## 8. Models and shelter

### 8.1 `GET /api/v1/models`

The BFF serves a committed JSON file (`MODELS_CATALOG_PATH`) and never calls W&B at runtime. All values are copied from the sources named in `source`.

```json
{
  "disclaimer": "FurCast is a research prototype. Its scores support inspection and experimentation, not automated shelter decisions or guarantees of adoption.",
  "models": [
    {
      "key": "adoption30d", "model": "lgbm",
      "question": "Probability of adoption in the next 30 days, given the animal is still in care on day d",
      "wandbRun": "dgc7360k", "wandbUrl": "https://forge.coreweave.com/wandb/furcast215/furcast215/runs/dgc7360k",
      "image": "us-central1-docker.pkg.dev/ac215-508611/furcast215/furcast-austin-los@sha256:f1a0b7afda7a827d82d69c4aa7551bd9d33ec212ab0f3fdfbd603b7fedfd18db",
      "trainingData": "Austin Animal Center, combined_competing/v1 (current + legacy records from 2020 on)",
      "population": "austin_animal_center",
      "validation": {"split": "frozen validation, 5,755 episodes",
        "metrics": {"d0/auc_adopt_30d": 0.814, "d0/brier_adopt_30d": 0.162, "d0/bss_adopt_30d": 0.256, "d0/citl_adopt_30d": -0.039, "d30/citl_adopt_30d": 0.016}},
      "limitations": ["At intake it predicts on average about 4 percentage points too low (d0/citl_adopt_30d = -0.039).", "Not the probability of eventual adoption.", "Validation metrics are somewhat optimistic (early stopping on validation)."],
      "source": "README.md §1.5, §2.1; src/deploy/cloud-run/austin/deployment-verification.md"
    },
    {
      "key": "remainingStay", "model": "cox_cs",
      "question": "Median remaining days until any exit, given still in care on day d",
      "wandbRun": "jdimt3hz", "wandbUrl": "https://forge.coreweave.com/wandb/furcast215/furcast215/runs/jdimt3hz",
      "image": "us-central1-docker.pkg.dev/ac215-508611/furcast215/furcast-austin-los@sha256:f1a0b7afda7a827d82d69c4aa7551bd9d33ec212ab0f3fdfbd603b7fedfd18db",
      "trainingData": "Austin Animal Center, current_competing/v1 (served file M1.joblib, numerically identical to jdimt3hz)",
      "population": "austin_animal_center",
      "validation": {"split": "frozen validation, 5,755 episodes",
        "metrics": {"median_exceed_rate@d0": 0.364, "median_exceed_rate@d30": 0.569, "median_exceed_rate_target": 0.5, "c_index@d0": 0.585, "c_index@d30": 0.558, "rmst_calib_bias_180_days": 5.6, "d30/rmst_calib_bias_180_days": -8.8}},
      "limitations": ["Time until any exit, not until adoption.", "Beyond the day-90 grid only a lower bound (90 - d) is returned.", "Median too long at intake (0.364 vs target 0.5) and too short at day 30 (0.569).", "Not called after 60 days in shelter."],
      "source": "README.md §1.1, §1.5"
    },
    {
      "key": "photoScore", "model": "pawpularity_baseline_v1",
      "question": "Estimated photo/profile engagement (1-100); not adoption probability",
      "wandbRun": null, "wandbUrl": null, "image": null,
      "trainingData": "PetFinder.my Pawpularity photos, data version pawpularity-v1-2026-10-16 (4,689 train / 1,562 validation)",
      "population": "petfinder_my",
      "validation": {"split": "VALIDATION split, 1,562 photos (metrics.json selected_validation; Ridge alpha was chosen on this split, so slightly optimistic). The test split (1,560 photos) was never scored: test_labels_opened = false.",
        "metrics": {"validation/rmse": 19.148, "validation/mae": 14.067, "validation/r2": 0.193, "validation/spearman": 0.395, "validation/constant_baseline_rmse": 21.315, "validation/constant_baseline_mae": 15.928}},
      "limitations": ["Photo/profile engagement proxy on PetFinder.my; not adoption probability or aesthetic truth.", "Different population (Malaysia); performance at US shelters not established.", "MAE about 14 score points."],
      "source": "docs/reports/pawpularity/2026-10-19/metrics.json; docs/pawpularity_handoff.md"
    },
    {
      "key": "breed", "model": "efficientnet_b3",
      "question": "Top-3 breed candidates from the cover photo, with an uncertainty review flag",
      "wandbRun": null, "wandbUrl": null, "image": null,
      "trainingData": "Oxford-IIIT Pet, oxford_clean_split_v1 (2,922 train / 730 validation / 3,669 test images)",
      "population": "oxford_iiit_pet",
      "validation": {"split": "TEST split (Oxford held-out test, 3,669 images; test_metrics.json)",
        "metrics": {"test/accuracy": 0.9384, "test/top3_accuracy": 0.9932, "test/macro_f1": 0.938}},
      "limitations": ["Closed set of 37 breeds; cannot reliably identify mixed breeds or other breeds.", "Scores are uncalibrated and not proof of ancestry; staff confirm.", "Class names differ from the Austin breed vocabulary (Appendix B)."],
      "source": "results/breed_identification/experiments/product_v1/test_metrics.json; docs/breed_identification_model_report.md"
    }
  ]
}
```

- Neither Pawpularity nor breed was tracked in W&B, so `wandbRun` is null for both. Their `image` is null until the module API is containerised (T9).
- Metric keys are prefixed with their split (`validation/`, `test/`, `d0/`, `d30/`), and `validation.split` names the split explicitly. The UI must show the split next to each metric.
- The Austin metrics are on the frozen **validation** split.

### 8.2 `GET /api/v1/shelter`, `PUT /api/v1/shelter`

```json
{"name": null, "address": null, "phone": null, "email": null, "openingHours": null, "website": null, "description": null, "updatedAt": null}
```

- `GET` returns all fields; they are null until set (the UI shows an empty state).
- `PUT` sends all fields except `updatedAt` and returns the saved object.
- Validation: `name` 1–100 characters; `email` must be a valid email; `website` must be an http(s) URL; other text ≤ 1,000 characters.
- There is one shelter only: no accounts or permissions.

---

## 9. Endpoint list

| Method | Path | § |
|---|---|---|
| POST | `/api/v1/auth/register`, `/api/v1/auth/accept-invitation` | 3.3 |
| GET | `/api/v1/auth/session`, `/api/v1/auth/workspaces` | 3.3 |
| POST | `/api/v1/workspace/invitations` | 3.3 |
| GET / DELETE | `/api/v1/workspace/members[/{uid}]` | 3.3 |
| GET / POST | `/api/v1/intakes` | 4.1a, 4.1 |
| GET / PUT | `/api/v1/intakes/{id}` | 4.1a |
| GET / POST / DELETE | `/api/v1/intakes/{id}/photos[/{photoId}]` | 4.1a, 4.2 |
| POST | `/api/v1/intakes/{id}/photos/rate` | 4.3 |
| POST | `/api/v1/intakes/{id}/estimate` | 4.4 |
| POST | `/api/v1/intakes/description-draft` | 4.4a |
| POST | `/api/v1/intakes/{id}/publish` | 4.5 |
| GET | `/api/v1/dashboard/summary` | 5.1 |
| GET | `/api/v1/animals` | 5.3 |
| GET / PATCH | `/api/v1/animals/{id}` | 5.4 |
| POST | `/api/v1/animals/{id}/photo` | 5.4 |
| DELETE | `/api/v1/animals/{id}/photos/{photoId}` | 5.4 |
| POST / PATCH | `/api/v1/animals/{id}/suggestions[/{sid}]` | 5.4 |
| GET | `/api/v1/media/{photoId}?expires&sig` (signed, no token) | 5.4 |
| GET | `/api/v1/health` (BFF liveness, no token) | 7.0 |
| GET | `/api/v1/monitoring/services`, `/predictions`, `/feedback` | 7.1–7.3 |
| GET | `/api/v1/models` | 8.1 |
| GET / PUT | `/api/v1/shelter` | 8.2 |

## 10. Frontend notes

- The frontend calls only the BFF. `VITE_USE_MOCK=true` uses MSW handlers that follow this contract.
- Mock data sources:
  - Austin numbers: only the README §2.4 results.
  - Pawpularity: the real MS2 output (`docs/evidence/ms2/pawpularity-20261022/logs/prediction-success.log`).
  - Breed: real model outputs from `docs/reports/breed_identification/external_commons_v1/predictions.json`, each fixture naming that path and the image `id`.
  - All fixtures are labelled as fixtures.
- These must be **shown directly**, not hidden in the source badge:
  - "At least N days" for a lower bound (a median is shown as a plain "N days", without "≈");
  - "Outside model range" with "Over 60 days in shelter";
  - that remaining stay runs until any exit, not only adoption: in the New Intake review, the Model Monitoring chart title and the "About these predictions" dialog. The dashboard table header no longer carries it.
  - "not an adoption probability" next to the photo score in the Model Monitoring histogram title. On the photo step of New Intake and Edit profile it is in the source badge next to "Upload Photos" (owner decision, 2026-11-30). The dashboard table does not show the photo score.
- No tiers, colour scales or thresholds on model outputs.

## 11. Open questions (TBD)

Resolved in v0.4: T1 (Firestore for records, Cloud Storage for photos), T9 (models run as Gateway containers), T12 (frontend 3000, BFF 9000) and T15 (Firebase Authentication with owner-managed workspaces).

| # | Question | Owner |
|---|---|---|
| T4 | Prediction refresh: background on read vs nightly job | API owner |
| T5 | Slow model calls: synchronous (150 s timeout) vs `202` + polling; if async, only §4.3, §4.4 and §5.4 change | API owner |
| T6 | Exit reason field | Team |
| T8 | `lgbm` missing-value handling. Its `schema.json` (read 2026-11-28) shows categories Cox does not have (§6.1). Which value should the BFF send for an unknown `intakeCondition`, `breedAtIntake` or `colorAtIntake`? `"__MISSING__"` is a learned category only for `intake_condition`, while lgbm also learned `"Unknown"` for condition, breed and color. | Model owner |
| T11 | Animals outside the training cohort (Euthanasia Request, DOA) | Team |
| T13 | ~~Reconcile with v0.1~~ — done in v0.3 (see changelog). Open from v0.1: whether a dismiss `reason` should be a required dropdown (v0.1 Q4), and whether staff identity will come from the shelter's own account system (v0.1 Q3, after MS4). | Owner |
| T14 | Should the dropdowns offer the lgbm-only values `intake_type = "Other"` and `"Unknown"` for condition, breed and color? Cox encodes them as infrequent. See T8. | Model owner / owner |

---

## Appendix — rule tables (shared by frontend and BFF)

Status after owner review (2026-11-28):
- A, B, D and F: **approved**.
- C: approved with the changes below.
- E: shown to the owner, awaiting a reply.

Each table has a `ruleId` that appears in `sourceInfo`. The frontend copy lives in `src/config/rules.ts`; the BFF keeps an identical copy.

### A. `oxford_species_v1` — species from the breed model's top-1 class

Source: the official Oxford-IIIT Pet annotations (`annotations/list.txt`, SPECIES column: 1 = Cat, 2 = Dog; Parkhi et al., 2012), which list 12 cat breeds and 25 dog breeds. The repository has no species metadata for these classes (checked: `class_names.json`, `config.json`, `provenance.json`, data-processor code), so the table is written out explicitly rather than inferred from capitalisation.

| Species | Oxford classes (exact `class_names.json` strings) |
|---|---|
| Cat (12) | `Abyssinian`, `Bengal`, `Birman`, `Bombay`, `British_Shorthair`, `Egyptian_Mau`, `Maine_Coon`, `Persian`, `Ragdoll`, `Russian_Blue`, `Siamese`, `Sphynx` |
| Dog (25) | `american_bulldog`, `american_pit_bull_terrier`, `basset_hound`, `beagle`, `boxer`, `chihuahua`, `english_cocker_spaniel`, `english_setter`, `german_shorthaired`, `great_pyrenees`, `havanese`, `japanese_chin`, `keeshond`, `leonberger`, `miniature_pinscher`, `newfoundland`, `pomeranian`, `pug`, `saint_bernard`, `samoyed`, `scottish_terrier`, `shiba_inu`, `staffordshire_bull_terrier`, `wheaten_terrier`, `yorkshire_terrier` |

12 + 25 = 37, which equals `class_names.json`.

### B. `oxford_to_austin_breed_v1` — preselect `breedAtIntake` (D2)

Only **exact** name matches between the Oxford class (underscores → spaces, case-insensitive) and the 28 Austin values in `feature_names.json` are included. Computed on 2026-11-28.

| Oxford class | → Austin `breedAtIntake` |
|---|---|
| `american_bulldog` | American Bulldog |
| `american_pit_bull_terrier` | American Pit Bull Terrier |
| `beagle` | Beagle |
| `boxer` | Boxer |
| `great_pyrenees` | Great Pyrenees |
| `Siamese` | Siamese |
| `yorkshire_terrier` | Yorkshire Terrier |

Near-misses, **excluded** (not the same name; staff choose):

| Oxford class | Closest Austin value(s) | Why excluded |
|---|---|---|
| `chihuahua` | Chihuahua - Smooth, Chihuahua - Long-hair | Austin splits by coat; a photo model would have to guess the coat |
| `staffordshire_bull_terrier` | American Staffordshire Terrier | Different breed |
| `german_shorthaired` | German Shepherd | Different breed |
| `miniature_pinscher` | Poodle - Miniature, Schnauzer - Miniature | Different breeds |

The other 26 Oxford classes have no Austin counterpart among the 28 known values.

**When it applies:**
- If the breed model's `assessment.status == "candidate"`, the mapped value pre-fills `breedAtIntake` (`prefill: true`).
- If the status is `uncertain`, the mapped value is only shown as a hint (e.g. "Model's top candidate maps to: American Pit Bull Terrier"), and the field stays empty for staff to choose.
- Either way, staff can change the value. A change is logged in `edits` (`field: "breed"`), and the value becomes `source: "staff"`.

**lgbm check** (`schema.json` of run `dgc7360k`, read-only, 2026-11-28): all 7 mapped values exist as `cat__breed_at_intake_<value>` in lgbm as well as in Cox, so both models encode them as known categories.

### C. Rule-generated suggestions (D3)

Only conditions that need **no numeric threshold**:

| `ruleId` | Condition | `message` | `actionLabel` | Closed when |
|---|---|---|---|---|
| `no_photo_v1` | Animal has no photo | "Add a photo so adopters can see {name}." | Add photo | A photo exists |
| `cover_not_highest_v1` | ≥ 2 photos with `ok` photo scores, and the cover is not the highest-scoring one | "Another photo scored higher than the current cover." | Change cover | Cover = highest, or < 2 scored photos |
| `no_description_v1` | `description.text` is empty | "Add a description to {name}'s profile." | Add description | Description not empty |
| `confirm_breed_v1` | `breed.assessment.requiresHumanReview` is true and staff have not confirmed the breed (no `breed` edit and no "Breed confirmed" action) | "The breed model flagged this breed as uncertain. Please confirm {name}'s breed." | Confirm breed | Staff confirm or edit the breed |

Added after review:

| `ruleId` | Condition | `message` | `actionLabel` | Closed when |
|---|---|---|---|---|
| `missing_model_inputs_v1` | Any of `ageDaysApprox`, `intakeType`, `intakeCondition`, `sexAtIntake`, `breedAtIntake`, `colorAtIntake` is `null` or `"__MISSING__"`. Real values are **not** missing — including `sexAtIntake = "Unknown"`, which is a valid category in both models' training data. | "Some intake details are unknown ({fields}); adding them can make predictions more specific." | Complete intake details | No field is missing |

Decided not to include:
- `not_featured_v1` (the homepage feature was removed in rev. 6).
- Any rule with a numeric threshold (e.g. "in shelter ≥ N days", "photo score < N", "p(adoption in 30 days) < N").

Open: is a value of `"Unknown"` for `intakeCondition`, `breedAtIntake` or `colorAtIntake` (an lgbm category, T14) "missing" for this rule? As drafted it is **not**, because only null and `"__MISSING__"` trigger the rule.

### D. Age (staff-entered)

| Item | Rule | Status |
|---|---|---|
| `ageDaysApprox` (`age_days_v2`) | Staff enter **one number with a unit**: years × 365, months × 30, or days × 1 (rounded to whole days); blank → null. Replaces v1 (years + months). | Updated 2026-11-28 (owner request) |
| Age group (`age_group_v1`) — **staff dropdown**; this rule only pre-fills it until staff choose | Current age = `ageDaysApprox + daysInShelter`. Puppy/Kitten < 180 days (dog → Puppy, cat → Kitten); Young 180–364; Adult 365–2,554; Senior ≥ 2,555. These are the prototype's labels "under 6 mo / 6 mo–1 yr / 1–7 yrs / 7+ yrs" (`src/lib/intake.ts` `AGE_HINTS`) converted with the rule above. | **Approved.** Used for display and the `ageGroup` filter only, never as a model input. `source: "rule"`. Badge text: "Simplified grouping for display only; the age at which an animal is considered senior differs by species and size." |

### G. Common coat colors (frontend dropdown)

The coat-color dropdown offers the **10 most frequent** `color_at_intake` values in the Austin training split (7,398 intakes, `results/austin_los/austin_current_competing/intake_features.csv` + `labels_and_splits.csv`), together 80.8% of intakes: Black (22.0%), Brown Tabby (16.6%), White (12.2%), Orange Tabby (7.7%), Blue (6.3%), Brown (5.1%), Tan (4.4%), Calico (2.4%), Torbie (2.1%), Tortoiseshell (2.1%). It also offers "Unknown" (null) and "Other…" (free text, ≤ 100 characters), so `colorAtIntake` stays free text in the API. **PENDING** owner confirmation of the cut at 10.

### E. Photo tips (template text, always shown, not about a specific photo)

Draft (`photo_tips_v1`):
1. Use natural light or a bright room; avoid flash glare.
2. Hold the camera at the animal's eye level.
3. Use a plain, uncluttered background.
4. Keep the animal's face in focus and fill most of the frame.
5. Take several photos; FurCast suggests the highest-scoring one as the cover.

### F. Display and monitoring numbers

| Item | Proposed | Status |
|---|---|---|
| `/monitoring/services` cache | 5 minutes | Approved |
| `pAdoptNext30` histogram bins | 10 bins of 0.1 | Approved |
| Remaining-stay histogram bins | 0–90 days in 10-day bins, plus a separate count of lower-bound-only medians | Approved |
| Photo-score histogram bins | 1–100 in 10-point bins | Approved |
| Feedback recent window | Last 30 days, plus all time | Approved |
| "This week" for `suggestionsActedThisWeek` | Monday 00:00 America/Chicago to now | Approved |
