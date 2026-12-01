# MS4 Firebase and distributed inference checklist

React uses the Firebase-backed BFF at `/api/v1`. It verifies Firebase Email/Password ID tokens, checks revocation, and requires a verified email and the `staff: true` claim. Firestore stores animals, intake photo metadata, suggestions, and shelter settings. An ordinary private Google Cloud Storage bucket holds photos. The existing Gateway supplies Breed, Pawpularity, and Austin results. PetFinder Adoption Speed stays available through its prepared-row API.

## Implemented

- [x] Preserve React, the existing login and edit pages, and mock mode.
- [x] Add the Firebase BFF and Compose overlay for React and the five inference containers.
- [x] Restrict draft photo operations to the staff member who created the draft. Give authorized staff access to shared published records.
- [x] Store photos privately and provide ten-minute signed preview URLs.
- [x] Add staff access tooling, Firebase rules, automated tests, and CI.

## Project setup

- [ ] Select or create a **dedicated Firebase project** under your team's account. Register a Web app, enable Email/Password, and add your demo host to authorized domains where needed. Copy the Web app's `apiKey`, `authDomain`, `projectId`, and `appId`. [Web setup](https://firebase.google.com/docs/web/setup) · [Password auth](https://firebase.google.com/docs/auth/web/password-auth)
- [ ] Create the default Firestore database in Native mode. Choose a private Google Cloud Storage bucket for photos, with uniform bucket-level access and public access prevention. A dedicated photo bucket keeps its IAM separate from the model artifact bucket. The bucket can be in a different GCP project. Confirm costs in the bucket's GCP project. [Firestore](https://firebase.google.com/docs/firestore/quickstart) · [Cloud Storage](https://cloud.google.com/storage/docs/access-control)
- [ ] Deploy the server-only rules to the dedicated or explicitly approved project. These rules deny direct Firestore client access and would block existing Firestore clients on a shared project. The BFF uses the Admin SDK for Firestore and Cloud IAM for the bucket. [Server-only rules](https://firebase.google.com/docs/rules/insecure-rules)

  ```bash
  firebase deploy --config infrastructure/firebase/firebase.json \
    --only firestore:rules --project YOUR_FIREBASE_PROJECT_ID
  ```

- [ ] Create staff users in Firebase Authentication and copy their UIDs. Verify their email addresses, then grant the custom claim with an operator identity that has Firebase Auth admin access. Use `--confirm-verified-email` only after independently verifying an account owner's email. Staff sign in again after access changes. [Custom claims](https://firebase.google.com/docs/auth/admin/custom-claims)

  ```bash
  gcloud auth application-default login
  uv sync --locked --project src/firebase-bff
  src/firebase-bff/.venv/bin/python infrastructure/firebase/grant_staff.py \
    --project YOUR_FIREBASE_PROJECT_ID --uid YOUR_STAFF_UID grant
  ```

  Use `revoke` with the same UID to remove access and invalidate sessions. Give the BFF a separate runtime identity. Typical IAM roles for its operations are Firebase Authentication Viewer, Cloud Datastore User, and bucket-scoped Storage Object User. The BFF uses Auth reads for revocation checks. Account administration belongs to the operator identity. [Admin SDK credentials](https://firebase.google.com/docs/admin/setup) · [Token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens)

## Run and verify

- [ ] Copy `.env.firebase.example` to `.env.firebase`. Fill in the four Web config values and set `FURCAST_GCS_BUCKET` to the bucket name without `gs://`. Set `FURCAST_GCS_PROJECT_ID` if the bucket is in a separate GCP project. Generate `FURCAST_MEDIA_SIGNING_KEY` with `openssl rand -hex 32`. Set `FURCAST_ADC_FILE` to the absolute path to the local ADC JSON outside the repository. Set `FURCAST_RUN_UID` and `FURCAST_RUN_GID` to the values from `id -u` and `id -g`. Keep the ADC file and signing key private.
- [ ] Stage real model artifacts as described in the [distributed inference runbook](../distributed-inference.md#local-runbook). Start the stack and check liveness and model readiness.

  ```bash
  docker compose --env-file .env.firebase -f compose.inference.yaml -f compose.firebase.yaml up --build -d
  curl -fsS http://localhost:3000/api/v1/health
  curl -fsS http://localhost:8080/api/ready
  ```

- [ ] Open `http://localhost:3000` and sign in as verified staff. Confirm `/api/v1/animals` returns 401 without a token and 403 for a verified user without the staff claim.
- [ ] Start an intake, upload a JPEG/PNG, rate it, estimate breed, and publish. Confirm the Austin values appear in the dashboard. Edit the record, restart the BFF, and confirm the record and photo still load. Check Firestore under `furcast/staff` and objects under `gs://YOUR_BUCKET/furcast/`.
- [ ] Verify a second staff account can read the published animal but cannot read the first user's unpublished intake. Test logout and account revocation.
- [ ] Before a shared deployment, run React and the BFF behind HTTPS. Attach the runtime identity to the BFF, keep the signing key in a managed secret, and give the BFF private access to the Gateway. The existing Pulumi stack covers inference VMs. The frontend and BFF require their own edge runtime.

## Pilot limits

Live mode starts with empty data. Mock fixtures remain in mock mode. Published records and intake photo metadata persist. Unsaved form fields stay in the browser's session storage keyed by staff UID. The pilot supports five photos per intake and 500 records per scanned collection. Austin predictions run on publish and edit. They are marked stale when the shelter day advances until refreshed on a record update. Breed returns its candidates and uncertainty. Staff confirm species and the official Austin breed field.

Run the credential-free BFF tests with:

```bash
uv sync --locked --project src/firebase-bff
PYTHONPATH=src/firebase-bff src/firebase-bff/.venv/bin/python -m unittest discover -s src/firebase-bff/tests -v
```
