# Staff text assistance: intake bios

This control is for shelter staff. It does not change a prediction or publish a profile without staff review. No new model training, saved prediction, or deployment is implied by adding it.

| Where | Try it | What to look for |
|---|---|---|
| New Intake → Profile Details → Description Draft | Confirm Buddy is an adult Boxer and add a behavior note such as "loves fetch". Select **Save & draft description**. Edit a sentence, then try **Regenerate**. | The draft uses the recorded facts and notes, and adds nothing else. A new version is offered, so the staff member can keep their own text. A saved edit is staff-authored; an unchanged, verified AI draft is labeled as such. |

**What the language model does.** Gemini writes one paragraph (at most 120 words requested) from the staff-entered profile: name, species, age group, sex, breed, coat color, spay/neuter, good-with answers, special needs and behavior notes. Unknown values and the structured vaccination status are omitted from the model input; vaccination-related sentences in notes are removed too. The system instruction tells Gemini to omit vaccination claims, use only the supplied facts, treat notes as data, and never repeat people's names or contact details. The BFF rejects output that is empty, too long, does not name the animal, or contains an email, URL or phone number. The text model is never asked to compute or explain a prediction.

**Vaccination is server-rendered.** Generated vaccination statements are removed regardless of polarity, time, subject or apparent agreement with the record. The BFF appends at most one sentence from the structured `profile.vaccination` field: fully vaccinated, partially vaccinated or not vaccinated. Unknown/missing adds no sentence. This is a statement about the intake record, not a claim about specific vaccines, dates, boosters, future care or other animals. Normal adoption prose, opportunity uses of “shot,” names such as Booster/K9, and an exactly recorded non-vaccine medication note are preserved. Recovery of clauses is conservative, and unresolved clinical references after a removed medical claim are removed as well. The final text is checked again before a receipt is issued.

`source: llm` means real generated prose remains in this **AI-assisted** composite, even if that prose is only the provider's greeting; the vaccination sentence itself is deterministic. If all model prose is removed, or the provider/shape checks fail, the response is `template`. See the [190-case review and remaining differences](../evidence/ms4/llm/pr14-vaccination-review/report.md). This is a bounded English vaccination guard, not a general verifier of every medical or behavioral claim.

**What leaves the BFF.** Vertex receives the writing instructions and a JSON of the generation fields listed above, **including the remaining free-text special needs and behavior notes**, so staff should not put adopter or former-owner details in those notes. Intake dates, intake type and condition, photos, record IDs and prediction values are never sent. Because the model writes freely, staff must read the draft before publishing; it can still phrase a fact more warmly than the notes do. A server-generated receipt ties the final composed text to its exact text and workspace. The frontend shows AI or template according to the response, including when the provider is disabled, times out, or returns unusable text. Authentication/permission failures are not represented as successful AI responses.

**Separate follow-up:** prompting staff to re-review an existing description after editing vaccination records is not implemented by this generation-time change. Keep my text, staff edits and manual publishing retain their existing behavior; generation does not save or publish a profile.

### Try the UI without cloud services

From the application checkout, with Node 24.12+:

```bash
cd src/frontend-app/my-app
npm ci
npm test
VITE_USE_MOCK=true npm run dev
```

Visit the local URL printed by Vite, sign in with demo values, and try the flow above. In mock mode generation uses templates; this path **cannot verify Vertex**.

### Enable and verify the real provider

Use the existing **live Firebase BFF** environment with real staff login and backend application default credentials. For the local stack started with `./furcast up`, add these lines to the git-ignored `.furcast-local.env`; for a server using `.env.firebase`, set them there:

```dotenv
FURCAST_LLM_ENABLED=true
FURCAST_LLM_PROJECT=ac215-508611
FURCAST_LLM_LOCATION=global
FURCAST_LLM_MODEL=gemini-3.5-flash-lite
```

Use a location supported by the chosen model and permitted for the project. The BFF identity needs permission to send prediction requests to Vertex AI; a browser API key is not used. `gemini-3.5-flash-lite` was verified against `ac215-508611` / `global` on 2026-12-01 ([smoke output](../evidence/ms4/llm/description_draft_live_smoke.txt)). Older names such as `gemini-2.5-flash` and `gemini-2.0-flash-001` now return 404 for this project. Avoid "thinking" models (e.g. `gemini-3.5-flash`): they spend about 900 extra tokens per draft and are slower, with no benefit for this task. The [Google REST reference](https://cloud.google.com/vertex-ai/generative-ai/docs/model-reference/inference) documents the provider call.

From the checkout that runs the stack, after building and starting the updated frontend and BFF with those settings:

```bash
docker compose --env-file .env.firebase -f compose.inference.yaml -f compose.firebase.yaml exec -T firebase-bff python smoke_staff_text.py --live
```

This sends one synthetic writing request; it does not read Firestore, train an Austin model or publish a profile. It **fails** if the response fell back to a template. To verify the entire chain including browser and auth, sign into the live UI, try the flow and check for the label **AI draft**. Set `FURCAST_LLM_ENABLED=false` and recreate the BFF to switch back to templates. A page that opens successfully alone does not verify the provider.

### Reproduce offline checks

```bash
# From the repository root
uv sync --locked --project src/firebase-bff
PYTHONPATH=src/firebase-bff src/firebase-bff/.venv/bin/python -m unittest discover -s src/firebase-bff/tests -v
src/firebase-bff/.venv/bin/python src/firebase-bff/smoke_staff_text.py
(cd src/frontend-app/my-app && npm ci && npm test && npm run lint && npm run build)
```

See the [API contract](backend_api_contract.md) and [OpenAPI schemas](openapi.yaml) for request and response fields. Offline tests cover provider success with controlled responses, fallback, staff edits and source verification, and access boundaries. They do not establish that this project has enabled Vertex or deployed these changes.
