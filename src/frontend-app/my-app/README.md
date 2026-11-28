# FurCast dashboard (frontend)

React 19 + Vite + TypeScript + Tailwind. Talks only to the FurCast BFF
([contract](../../../docs/ms4/backend_api_contract.md), [OpenAPI](../../../docs/ms4/openapi.yaml)).
Project overview, screenshots and open items: main README, Part 6.

```bash
npm ci
cp .env.example .env.local   # VITE_API_MODE=mock | real, VITE_API_BASE_URL
npm run dev                  # http://localhost:5173
npm test                     # Vitest: display rules, form ↔ PredictionInput, mock BFF, OpenAPI contract
npm run lint && npm run build
```

| Path | Contents |
|---|---|
| `src/api/` | `types.ts` (mirrors openapi.yaml), `client.ts` (interface + `ApiError`), `httpClient.ts` (real), `mock/` (fixtures + in-memory BFF), `validation.ts` (shared request rules) |
| `src/lib/predictionDisplay.ts` | How every prediction status and value is shown (no thresholds) |
| `src/lib/modelCopy.ts` | Model card text (from the MS3 README and model reports) |
| `src/lib/austinVocabulary.ts` | Generated dropdown values from the fitted Cox preprocessor |
| `src/pages/` | Dashboard / animals list, animal detail, new intake, about the models |
| `tests/` | Vitest suites; `contractSchema.ts` loads `docs/ms4/openapi.yaml` |

Mock-data provenance is documented at the top of `src/api/mock/fixtures.ts`.
