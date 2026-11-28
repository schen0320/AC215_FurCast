// src/api/mock/mockClient.ts
// In-memory BFF used when VITE_API_MODE=mock. Implements the contract's rules
// (status derivation, > 60-day window, sorting, validation, errors) without any model.
// It never invents predictions: new animals / photos get status "not_available" with
// reason "mock_mode". Data lives in memory and resets on page reload.

import { ApiError, type ApiClient } from "@/api/client";
import type {
  Animal,
  AnimalCreate,
  AnimalList,
  AnimalUpdate,
  ErrorCode,
  ListAnimalsParams,
  ModelCatalog,
  Photo,
  RescoreTarget,
} from "@/api/types";
import { normalizeIntake, validateAnimalCreate, validateAnimalUpdate } from "@/api/validation";
import { adoption, buildFixtureAnimals, emptyBreed, emptyPhotoScore, remaining } from "@/api/mock/fixtures";
import catalog from "@/api/mock/modelCatalog.json";
import { daysBetween, monthOf, todayInChicago } from "@/lib/chicagoDate";

export const MOCK_REASON = "mock_mode";
const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const MODEL_WINDOW_MAX_DAY = 60;

export interface MockOptions {
  latencyMs?: number;
  today?: () => string; // America/Chicago date, injectable for tests
  now?: () => string; // ISO timestamp
}

function fail(status: number, code: ErrorCode, error: string, fields?: string[]): never {
  throw new ApiError(status, { error, code, ...(fields ? { fields } : {}) });
}

export function createMockClient(options: MockOptions = {}): ApiClient & { reset(): void } {
  const latency = options.latencyMs ?? 250;
  const today = options.today ?? (() => todayInChicago());
  const now = options.now ?? (() => new Date().toISOString());

  let db: Map<string, Animal> | null = null;
  let seq = 2000;

  function store(): Map<string, Animal> {
    if (!db) db = new Map(buildFixtureAnimals(today(), now()).map((a) => [a.animal_id, a]));
    return db;
  }

  const wait = () => new Promise((r) => setTimeout(r, latency));
  const clone = <T>(v: T): T => structuredClone(v);

  function find(id: string): Animal {
    const a = store().get(id);
    if (!a) fail(404, "not_found", "Animal not found.");
    return a;
  }

  // Re-derive date fields and statuses from the contract rules (§4.1, §6)
  function refresh(a: Animal): Animal {
    const t = today();
    const d = daysBetween(a.intake_date, a.exit_date ?? t);
    a.days_in_shelter = d;
    a.intake_month = monthOf(a.intake_date);
    const p = a.predictions;
    p.computed_for_date = t;
    p.days_in_shelter = d;

    if (a.status === "exited") {
      for (const sub of [p.adoption_30d, p.remaining_stay]) {
        if (sub.status !== "not_available") {
          sub.status = "not_available";
          sub.reason = "animal_exited";
        }
      }
    } else if (d > MODEL_WINDOW_MAX_DAY) {
      p.adoption_30d = adoption("outside_model_window", "days_in_shelter_gt_60", null, null, null);
      p.remaining_stay = remaining("outside_model_window", "days_in_shelter_gt_60", null, null, null);
    } else if (p.adoption_30d.status === "outside_model_window") {
      p.adoption_30d = adoption("not_available", MOCK_REASON, null, null, null);
      p.remaining_stay = remaining("not_available", MOCK_REASON, null, null, null);
    }

    const cover = a.photos.find((ph) => ph.photo_id === a.cover_photo_id) ?? null;
    p.breed = cover ? clone(cover.breed) : emptyBreed("no_photo", null, null);
    p.photo_score = cover ? clone(cover.photo_score) : emptyPhotoScore("no_photo", null, null);
    return a;
  }

  // Austin "recompute" in mock mode: no model → not_available (or outside window)
  function resetAustin(a: Animal) {
    a.predictions.adoption_30d = adoption("not_available", MOCK_REASON, null, null, null);
    a.predictions.remaining_stay = remaining("not_available", MOCK_REASON, null, null, null);
  }

  // ---------- list: filter / search / sort / paginate (contract §7.2) ----------

  function sortValue(a: Animal, key: NonNullable<ListAnimalsParams["sort"]>): number | string | null {
    const p = a.predictions;
    switch (key) {
      case "name":
        return a.name.toLowerCase();
      case "days_in_shelter":
        return a.days_in_shelter;
      case "intake_date":
        return a.intake_date;
      case "p_adopt_next30":
        return p.adoption_30d.p_adopt_next30;
      case "remaining_stay": {
        const r = p.remaining_stay;
        // lower bound ranks just after an equal exact estimate
        if (r.exceeds_prediction_window && r.lower_bound_days !== null) return r.lower_bound_days + 0.5;
        return r.estimated_days;
      }
      case "photo_score":
        return p.photo_score.display_score_1_100;
      case "breed":
        return p.breed.predictions?.[0]?.breed.toLowerCase() ?? null;
    }
  }

  function list(params: ListAnimalsParams = {}): AnimalList {
    const status = params.status ?? "in_care";
    const sort = params.sort ?? "days_in_shelter";
    const order = params.order ?? "desc";
    const page = Math.max(1, Math.floor(params.page ?? 1));
    const pageSize = Math.min(100, Math.max(1, Math.floor(params.page_size ?? 25)));
    const q = params.q?.trim().toLowerCase() ?? "";

    let rows = [...store().values()].map(refresh);
    if (status !== "all") rows = rows.filter((a) => a.status === status);
    if (params.species) rows = rows.filter((a) => a.intake.species === params.species);
    if (q) {
      rows = rows.filter(
        (a) =>
          a.name.toLowerCase().includes(q) ||
          a.animal_id.toLowerCase().includes(q) ||
          (a.intake.breed_at_intake ?? "").toLowerCase().includes(q)
      );
    }
    const sign = order === "asc" ? 1 : -1;
    rows.sort((x, y) => {
      const a = sortValue(x, sort);
      const b = sortValue(y, sort);
      if (a === null && b === null) return x.name.localeCompare(y.name);
      if (a === null) return 1; // nulls last in both directions
      if (b === null) return -1;
      const diff = typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b));
      return diff === 0 ? x.name.localeCompare(y.name) : diff * sign;
    });
    const total = rows.length;
    const start = (page - 1) * pageSize;
    return { items: clone(rows.slice(start, start + pageSize)), page, page_size: pageSize, total, as_of_date: today() };
  }

  // ---------- client ----------

  return {
    mode: "mock",

    reset() {
      db = null;
    },

    async health() {
      await wait();
      return {
        status: "ok",
        time: now(),
        dependencies: {
          austin: { last_status: "unknown", last_checked_at: null },
          module_api: { last_status: "unknown", last_checked_at: null },
        },
      };
    },

    async listAnimals(params) {
      await wait();
      return list(params);
    },

    async getAnimal(id) {
      await wait();
      return clone(refresh(find(id)));
    },

    async createAnimal(body: AnimalCreate) {
      await wait();
      const fields = validateAnimalCreate(body, today());
      if (fields.length) fail(422, "validation_error", "invalid request", fields);
      const id = `an_${++seq}`;
      const ts = now();
      const animal: Animal = {
        animal_id: id,
        episode_id: `ep_${seq}`,
        name: body.name.trim(),
        status: "in_care",
        exit_date: null,
        intake_date: body.intake_date,
        intake: normalizeIntake(body.intake),
        intake_month: monthOf(body.intake_date),
        days_in_shelter: 0,
        photos: [],
        cover_photo_id: null,
        profile: body.profile ?? null,
        predictions: {
          computed_for_date: today(),
          days_in_shelter: 0,
          adoption_30d: adoption("not_available", MOCK_REASON, null, null, null),
          remaining_stay: remaining("not_available", MOCK_REASON, null, null, null),
          breed: emptyBreed("no_photo", null, null),
          photo_score: emptyPhotoScore("no_photo", null, null),
        },
        created_at: ts,
        updated_at: ts,
      };
      store().set(id, refresh(animal));
      return clone(animal);
    },

    async updateAnimal(id, body: AnimalUpdate) {
      await wait();
      const a = find(id);
      const fields = validateAnimalUpdate(body, a, today());
      if (body.cover_photo_id && !a.photos.some((p) => p.photo_id === body.cover_photo_id)) {
        fields.push("cover_photo_id");
      }
      if (fields.length) fail(422, "validation_error", "invalid request", fields);
      if (body.status === "exited" && a.status === "exited") fail(409, "conflict", "Animal has already exited.");

      if (body.name !== undefined) a.name = body.name.trim();
      if (body.profile !== undefined) a.profile = { ...(a.profile ?? {}), ...body.profile };
      if (body.cover_photo_id !== undefined) a.cover_photo_id = body.cover_photo_id;
      if (body.intake !== undefined || body.intake_date !== undefined) {
        if (body.intake) a.intake = normalizeIntake({ ...a.intake, ...body.intake });
        if (body.intake_date) a.intake_date = body.intake_date;
        resetAustin(a); // the BFF would recompute; the mock has no model
      }
      if (body.status === "exited") {
        a.status = "exited";
        a.exit_date = body.exit_date ?? null;
      }
      a.updated_at = now();
      return clone(refresh(a));
    },

    async uploadPhoto(id, file: File): Promise<Photo> {
      await wait();
      const a = find(id);
      if (file.type !== "image/jpeg" && file.type !== "image/png") {
        fail(415, "unsupported_media_type", "Upload a JPEG or PNG image.");
      }
      if (file.size > MAX_IMAGE_BYTES) fail(413, "payload_too_large", "Image exceeds 8 MB.");
      const photoId = `ph_${++seq}`;
      const photo: Photo = {
        photo_id: photoId,
        url: URL.createObjectURL(file),
        content_type: file.type,
        uploaded_at: now(),
        breed: emptyBreed("not_available", MOCK_REASON, photoId),
        photo_score: emptyPhotoScore("not_available", MOCK_REASON, photoId),
      };
      a.photos.push(photo);
      if (!a.cover_photo_id) a.cover_photo_id = photoId;
      a.updated_at = now();
      refresh(a);
      return clone(photo);
    },

    async deletePhoto(id, photoId) {
      await wait();
      const a = find(id);
      if (!a.photos.some((p) => p.photo_id === photoId)) fail(404, "not_found", "Photo not found.");
      a.photos = a.photos.filter((p) => p.photo_id !== photoId);
      if (a.cover_photo_id === photoId) a.cover_photo_id = a.photos[0]?.photo_id ?? null;
      a.updated_at = now();
      refresh(a);
    },

    async rescore(id, targets?: RescoreTarget[]) {
      await wait();
      const a = find(id);
      if (targets && (targets.length === 0 || targets.some((t) => !["austin", "breed", "photo_score"].includes(t)))) {
        fail(422, "validation_error", "invalid request", ["targets"]);
      }
      // No model in mock mode: statuses are re-derived, values are left as they are.
      return clone(refresh(a));
    },

    async listModels() {
      await wait();
      // JSON copied verbatim from contract §7.9; shape checked against openapi.yaml in tests
      return clone(catalog as unknown as ModelCatalog);
    },
  };
}
