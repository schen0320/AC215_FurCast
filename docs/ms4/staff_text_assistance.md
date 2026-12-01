# Staff text assistance: intake bios and Austin estimates

These two controls are for shelter staff. Neither changes a prediction or publishes a profile without staff review. No new model training, saved prediction, or deployment is implied by adding them.

| Where | Try it | What to look for |
|---|---|---|
| New Intake → Profile Details → Description Draft | Confirm Buddy is an adult Boxer. Select **Save & draft description**. Edit a sentence, then try **Regenerate**. | The draft uses recorded facts. A new version is offered, so the staff member can keep their own text. A saved edit is staff-authored; an unchanged, verified AI draft is labeled as such. |
| Dashboard → select an animal → beneath its Austin estimates | Select **Explain these estimates**. If the record shows 26% and 47 days, check that both numbers agree with the cards. | 26% means adoption in the **next 30 days**, conditional on still being in care. 47 days is the estimated **median time remaining until any exit**, not a guaranteed adoption date. A lower bound stays a lower bound. No current estimates means no AI explanation is requested by the UI. |

**What the language model does.** For a bio, Gemini drafts a short paragraph using placeholders. The BFF checks the clauses and inserts staff-reviewed facts; it discards copy that adds unsupported claims. For Austin, Gemini chooses how to phrase and order an explanation from permitted sentences. The BFF inserts the stored model values and checks the horizon, current shelter day, and whether the stay estimate is exact, bounded, or missing. The text model is not asked to compute a probability or to infer *why* a particular animal received a score.

**What leaves the BFF.** Vertex receives the writing instructions and applicable placeholder/phrase options. Names, photos, private notes, identifiers and numerical prediction values are not part of the provider prompt. A server-generated receipt ties an AI bio to its exact text and workspace. The frontend shows AI or template according to the response, including when the provider is disabled, times out, or returns unusable text. Authentication/permission failures are not represented as successful AI responses.

### Try the UI without cloud services

From the application checkout, with Node 24.12+:

```bash
cd src/frontend-app/my-app
npm ci
npm test
VITE_USE_MOCK=true npm run dev
```

Visit the local URL printed by Vite, sign in with demo values, and try the two flows above. In mock mode generation uses templates; this path **cannot verify Vertex**.

### Enable and verify the real provider

Use the existing **live Firebase BFF** environment with real staff login and backend application default credentials. In the server’s existing private `.env.firebase`, set:

```dotenv
FURCAST_LLM_ENABLED=true
FURCAST_LLM_PROJECT=ac215-508611
FURCAST_LLM_LOCATION=global
FURCAST_LLM_MODEL=<Gemini publisher model enabled for your project and location>
```

Use a location supported by the chosen model and permitted for the project. The BFF identity needs permission to send prediction requests to Vertex AI; a browser API key is not used. The placeholders above are configuration, not evidence of a provisioned model. The [Google REST reference](https://cloud.google.com/vertex-ai/generative-ai/docs/model-reference/inference) documents the provider call.

From the checkout that runs the stack, after building and starting the updated frontend and BFF with those settings:

```bash
docker compose --env-file .env.firebase -f compose.inference.yaml -f compose.firebase.yaml exec -T firebase-bff python smoke_staff_text.py --live
```

This sends two synthetic writing requests; it does not read Firestore, train an Austin model or publish a profile. It **fails** if either response fell back to a template. To verify the entire chain including browser and auth, sign into the live UI, try the two flows and check the labels **AI draft** and **AI-assisted explanation**. Set `FURCAST_LLM_ENABLED=false` and recreate the BFF to switch back to templates. A page that opens successfully alone does not verify the provider.

### Reproduce offline checks

```bash
# From the repository root
uv sync --locked --project src/firebase-bff
PYTHONPATH=src/firebase-bff src/firebase-bff/.venv/bin/python -m unittest discover -s src/firebase-bff/tests -v
src/firebase-bff/.venv/bin/python src/firebase-bff/smoke_staff_text.py
(cd src/frontend-app/my-app && npm ci && npm test && npm run lint && npm run build)
```

See the [API contract](backend_api_contract.md) and [OpenAPI schemas](openapi.yaml) for request and response fields. Offline tests cover provider success with controlled responses, fallback, staff edits and source verification, access boundaries, and unavailable/stale predictions. They do not establish that this project has enabled Vertex or deployed these changes.
