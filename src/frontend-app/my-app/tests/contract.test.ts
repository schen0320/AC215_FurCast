// Contract consistency: every mock response must validate against docs/ms4/openapi.yaml.
import { describe, expect, it } from "vitest";
import { createMockClient } from "@/api/mock/mockClient";
import catalog from "@/api/mock/modelCatalog.json";
import type { Animal, PredictionStatus } from "@/api/types";
import { contractJsonExamples, validate } from "./contractSchema";

const TODAY = "2026-11-28";
const NOW = "2026-11-28T18:00:00.000Z";
const client = () => createMockClient({ latencyMs: 0, today: () => TODAY, now: () => NOW });

async function allAnimals(): Promise<Animal[]> {
  return (await client().listAnimals({ status: "all", page_size: 100 })).items;
}

describe("mock responses match openapi.yaml", () => {
  it("list response validates", async () => {
    const list = await client().listAnimals({ status: "all", page_size: 100 });
    expect(validate("AnimalList", list)).toEqual([]);
  });

  it("every fixture animal validates as Animal", async () => {
    for (const a of await allAnimals()) expect(validate("Animal", a), a.name).toEqual([]);
  });

  it("health and models validate", async () => {
    const c = client();
    expect(validate("Health", await c.health())).toEqual([]);
    expect(validate("ModelCatalog", await c.listModels())).toEqual([]);
  });

  it("created animals and uploaded photos validate", async () => {
    const c = client();
    const created = await c.createAnimal({
      name: "Test",
      intake_date: "2026-11-20",
      intake: {
        species: "Cat",
        intake_type: null,
        intake_condition: null,
        sex_at_intake: null,
        breed_at_intake: null,
        color_at_intake: null,
        age_days_approx: null,
      },
    });
    expect(validate("Animal", created)).toEqual([]);
    const photo = await c.uploadPhoto(created.animal_id, new File([new Uint8Array(10)], "a.png", { type: "image/png" }));
    expect(validate("Photo", photo)).toEqual([]);
    expect(validate("Animal", await c.getAnimal(created.animal_id))).toEqual([]);
  });

  it("validation errors use the contract error body", async () => {
    try {
      await client().createAnimal({ name: "", intake_date: "2099-01-01", intake: {} as never });
      throw new Error("expected 422");
    } catch (e) {
      const err = e as { status: number; code: string; message: string; fields: string[] };
      expect(err.status).toBe(422);
      expect(validate("Error", { error: err.message, code: err.code, fields: err.fields })).toEqual([]);
      expect(err.fields).toEqual(expect.arrayContaining(["name", "intake_date", "intake.species"]));
    }
  });
});

describe("fixtures cover every case required by the plan", () => {
  it("covers each status and edge case", async () => {
    const animals = await allAnimals();
    const statuses = new Set<PredictionStatus>();
    for (const a of animals) {
      const p = a.predictions;
      [p.adoption_30d, p.remaining_stay, p.breed, p.photo_score].forEach((s) => statuses.add(s.status));
    }
    expect([...statuses].sort()).toEqual(["model_error", "no_photo", "not_available", "ok", "outside_model_window"]);
    expect(animals.some((a) => a.predictions.remaining_stay.exceeds_prediction_window === true)).toBe(true);
    expect(animals.some((a) => a.days_in_shelter > 60 && a.predictions.adoption_30d.status === "outside_model_window")).toBe(true);
    expect(animals.some((a) => a.intake.age_days_approx === null)).toBe(true);
    // model_error with retained values and without
    const errs = animals.map((a) => a.predictions.remaining_stay).filter((r) => r.status === "model_error");
    expect(errs.some((r) => r.estimated_days !== null)).toBe(true);
    expect(errs.some((r) => r.estimated_days === null)).toBe(true);
  });

  it("Austin values are exactly the four real MS3 results", async () => {
    const real = new Map([
      [0, [0.218804, 28, null]],
      [14, [0.25959706954006706, 47, null]],
      [30, [0.243357, 46, null]],
      [60, [0.229983, null, 30]],
    ]);
    for (const a of await allAnimals()) {
      const ad = a.predictions.adoption_30d;
      const rs = a.predictions.remaining_stay;
      if (ad.p_adopt_next30 === null) continue;
      expect(real.has(ad.days_in_shelter!), a.name).toBe(true);
      expect([ad.p_adopt_next30, rs.estimated_days, rs.lower_bound_days]).toEqual(real.get(ad.days_in_shelter!));
    }
  });
});

describe("contract document", () => {
  it("model catalog fixture equals the contract §7.9 JSON", () => {
    const block = contractJsonExamples().find(
      (o) => typeof o === "object" && o !== null && "disclaimer" in o && "models" in o
    );
    expect(catalog).toEqual(block);
  });

  it("full JSON examples in the contract validate", () => {
    for (const ex of contractJsonExamples()) {
      const o = ex as Record<string, unknown>;
      if ("animal_id" in o && "predictions" in o) expect(validate("Animal", o)).toEqual([]);
      else if ("photo_id" in o && "breed" in o) expect(validate("Photo", o)).toEqual([]);
      else if ("dependencies" in o) expect(validate("Health", o)).toEqual([]);
      else if ("models" in o) expect(validate("ModelCatalog", o)).toEqual([]);
    }
  });
});
