// src/mocks/handlers.ts
// MSW request handlers implementing docs/ms4/openapi.yaml on top of the in-memory mock BFF
// (src/mocks/db.ts). Reusable outside the browser:
//   browser: src/mocks/browser.ts  → setupWorker(...handlers)
//   tests:   import { handlers, resetMockData } from "@/mocks/handlers";
//            setupServer(...handlers) from "msw/node"; call resetMockData() between tests
// Add "?mockError=1" to the page URL to make GET requests fail (to see error states).

import { delay, http, HttpResponse } from "msw";
import type { AgeGroup, AnimalSortKey, IntakeSubmission, ListAnimalsParams, PredictionStatus, Species } from "@/types/api";
import catalog from "@/mocks/fixtures/modelCatalog.json";
import { mockEstimateExplanation } from "@/lib/estimateExplanation";
import * as mock from "@/mocks/db";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "/api/v1").replace(/\/+$/, "");

// Reset the in-memory mock data to the seed fixtures (useful between tests)
export const resetMockData = mock.resetDb;
const url = (path: string) => `${BASE}${path}`;

const FAST_MS = 300;
const MODEL_MS = 1500; // pretend model latency for rate / estimate / photo upload

function mockErrorRequested(): boolean {
  return typeof window !== "undefined" && new URLSearchParams(window.location.search).has("mockError");
}

// Run a mock operation; convert MockHttpError to the contract error body
async function handle<T>(fn: () => T | Promise<T>, opts: { ms?: number; status?: number; read?: boolean } = {}) {
  await delay(opts.ms ?? FAST_MS);
  if (opts.read && mockErrorRequested()) {
    return HttpResponse.json({ error: { code: "INTERNAL_ERROR", message: "Simulated server error (mockError)." } }, { status: 500 });
  }
  try {
    const body = await fn();
    if (body === undefined) return new HttpResponse(null, { status: 204 });
    return HttpResponse.json(body as object, { status: opts.status ?? 200 });
  } catch (e) {
    if (e instanceof mock.MockHttpError) {
      return HttpResponse.json(
        { error: { code: e.code, message: e.message, ...(e.fields ? { fields: e.fields } : {}) }, ...(e.extra ?? {}) },
        { status: e.status }
      );
    }
    console.error(e);
    return HttpResponse.json({ error: { code: "INTERNAL_ERROR", message: "Unexpected mock error." } }, { status: 500 });
  }
}

const csv = <T extends string>(v: string | null) => (v ? (v.split(",").filter(Boolean) as T[]) : undefined);
const int = (v: string | null) => (v === null ? undefined : Number(v));

export const handlers = [
  // Draft login (contract §3.3). Mock: any well-formed email with a non-empty password signs in.
  http.post(url("/auth/login"), async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as { email?: unknown; password?: unknown };
    return handle(() => mock.login(body));
  }),
  http.post(url("/auth/logout"), () => handle(() => undefined, { ms: 100 })),

  http.get(url("/health"), () => handle(() => ({ status: "ok", time: new Date().toISOString(), version: "0.3.0-mock" }), { ms: 50 })),

  // ----- dashboard / animals -----
  http.get(url("/dashboard/summary"), () => handle(() => mock.getSummary(), { read: true })),

  http.get(url("/animals"), ({ request }) =>
    handle(
      () => {
        const q = new URL(request.url).searchParams;
        const params: ListAnimalsParams = {
          status: (q.get("status") as ListAnimalsParams["status"]) ?? undefined,
          search: q.get("search") ?? undefined,
          species: csv<Species>(q.get("species")),
          ageGroup: csv<AgeGroup>(q.get("ageGroup")),
          sort: (q.get("sort") as AnimalSortKey) ?? undefined,
          order: (q.get("order") as "asc" | "desc") ?? undefined,
          page: int(q.get("page")),
          pageSize: int(q.get("pageSize")),
          predictionStatus: csv<PredictionStatus>(q.get("predictionStatus")),
          hasPhoto: q.has("hasPhoto") ? q.get("hasPhoto") === "true" : undefined,
        };
        return mock.listAnimals(params);
      },
      { read: true }
    )
  ),

  http.get(url("/animals/:id"), ({ params }) => handle(() => mock.getAnimal(String(params.id)), { read: true })),

  http.post(url("/animals/:id/explain-estimates"), ({ params }) =>
    handle(() => mockEstimateExplanation(mock.getAnimal(String(params.id))), { read: true })
  ),

  http.patch(url("/animals/:id"), async ({ params, request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    return handle(() => mock.updateAnimal(String(params.id), body));
  }),

  http.post(url("/animals/:id/photo"), async ({ params, request }) => {
    const form = await request.formData();
    const file = form.get("file");
    return handle(
      () => {
        if (!(file instanceof File)) throw new mock.MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["file"]);
        return mock.uploadAnimalPhoto(String(params.id), file);
      },
      { ms: MODEL_MS }
    );
  }),

  http.delete(url("/animals/:id/photos/:photoId"), ({ params }) =>
    handle(() => mock.deleteAnimalPhoto(String(params.id), String(params.photoId)))
  ),

  http.post(url("/animals/:id/suggestions"), async ({ params, request }) => {
    const body = (await request.json()) as { message?: string; actionLabel?: string };
    return handle(() => mock.addSuggestion(String(params.id), body), { status: 201 });
  }),

  http.patch(url("/animals/:id/suggestions/:sid"), async ({ params, request }) => {
    const body = (await request.json()) as Parameters<typeof mock.updateSuggestion>[2];
    return handle(() => mock.updateSuggestion(String(params.id), String(params.sid), body));
  }),

  // ----- intake -----
  http.post(url("/intakes"), () => handle(() => mock.createIntake(), { status: 201 })),

  http.post(url("/intakes/:id/photos/rate"), async ({ params, request }) => {
    const body = (await request.json().catch(() => ({}))) as { photoIds?: string[] };
    return handle(() => mock.ratePhotos(String(params.id), body.photoIds), { ms: MODEL_MS });
  }),

  http.post(url("/intakes/:id/photos"), async ({ params, request }) => {
    const form = await request.formData();
    const files = form.getAll("files").filter((f): f is File => f instanceof File);
    return handle(() => mock.addIntakePhotos(String(params.id), files), { status: 201 });
  }),

  http.delete(url("/intakes/:id/photos/:photoId"), ({ params }) =>
    handle(() => {
      mock.deleteIntakePhoto(String(params.id), String(params.photoId));
      return undefined;
    })
  ),

  http.post(url("/intakes/:id/estimate"), async ({ params, request }) => {
    const body = (await request.json()) as { coverPhotoId?: string };
    return handle(() => mock.estimate(String(params.id), body.coverPhotoId), { ms: MODEL_MS });
  }),

  http.post(url("/intakes/:id/publish"), async ({ params, request }) => {
    const body = (await request.json()) as IntakeSubmission;
    return handle(() => mock.publish(String(params.id), body), { ms: 800, status: 201 });
  }),

  // ----- models / monitoring / shelter -----
  http.get(url("/models"), () => handle(() => catalog, { read: true })),

  http.get(url("/monitoring/services"), () =>
    handle(
      () => ({
        checkedAt: new Date().toISOString(),
        services: [
          // Values from the 2026-11-28 smoke test (docs/evidence/ms4/frontend/austin_cloud_run_smoke.json)
          { key: "austin", name: "Austin model API (Cloud Run)", status: "up", httpStatus: 200, latencyMs: 30618, healthMeaning: "models_loaded", latencyIncludesColdStart: true, detail: "Mock: last recorded check (2026-11-28 smoke test)" },
          { key: "moduleApi", name: "Module API (breed, pawpularity)", status: "unknown", httpStatus: null, latencyMs: null, healthMeaning: "process_alive", latencyIncludesColdStart: false, detail: "Mock mode: not checked" },
          { key: "bff", name: "FurCast BFF", status: "up", httpStatus: 200, latencyMs: 0, healthMeaning: "process_alive", latencyIncludesColdStart: false, detail: "Mock service worker" },
        ],
      }),
      { read: true, ms: 600 }
    )
  ),

  http.get(url("/monitoring/predictions"), () => handle(() => mock.predictionDistribution(), { read: true })),

  http.get(url("/monitoring/feedback"), ({ request }) => {
    const w = new URL(request.url).searchParams.get("window") ?? "all_time";
    return handle(() => {
      if (w !== "all_time" && w !== "recent") throw new mock.MockHttpError(400, "INVALID_PARAMETER", "window must be all_time or recent");
      return mock.staffFeedback(w);
    }, { read: true });
  }),

  http.get(url("/shelter"), () => handle(() => mock.getShelter(), { read: true })),

  http.put(url("/shelter"), async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    return handle(() => mock.putShelter(body));
  }),
];
