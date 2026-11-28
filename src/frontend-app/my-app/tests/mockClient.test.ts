// Mock BFF follows the contract rules (sorting, > 60-day window, exit, errors).
import { describe, expect, it } from "vitest";
import { createMockClient, MOCK_REASON } from "@/api/mock/mockClient";
import { ApiError } from "@/api/client";

const TODAY = "2026-11-28";
const make = () => createMockClient({ latencyMs: 0, today: () => TODAY, now: () => "2026-11-28T18:00:00.000Z" });

describe("listAnimals", () => {
  it("defaults to animals in care", async () => {
    const list = await make().listAnimals();
    expect(list.items.every((a) => a.status === "in_care")).toBe(true);
    expect(list.as_of_date).toBe(TODAY);
  });

  it("puts null values last in both sort directions", async () => {
    for (const order of ["asc", "desc"] as const) {
      const { items } = await make().listAnimals({ sort: "p_adopt_next30", order, page_size: 100 });
      const values = items.map((a) => a.predictions.adoption_30d.p_adopt_next30);
      const firstNull = values.indexOf(null);
      expect(firstNull).toBeGreaterThan(0);
      expect(values.slice(firstNull).every((v) => v === null)).toBe(true);
    }
  });

  it("ranks a lower bound after an equal exact estimate", async () => {
    const { items } = await make().listAnimals({ sort: "remaining_stay", order: "asc", page_size: 100 });
    const labels = items
      .map((a) => a.predictions.remaining_stay)
      .filter((r) => r.estimated_days !== null || r.lower_bound_days !== null)
      .map((r) => (r.exceeds_prediction_window ? `>=${r.lower_bound_days}` : `${r.estimated_days}`));
    expect(labels).toEqual(["28", ">=30", "46", "47", "47"]);
  });

  it("filters by species and searches by name", async () => {
    const cats = await make().listAnimals({ species: "Cat" });
    expect(cats.items.every((a) => a.intake.species === "Cat")).toBe(true);
    const q = await make().listAnimals({ q: "rex" });
    expect(q.items.map((a) => a.name)).toEqual(["Rex"]);
  });

  it("paginates", async () => {
    const p2 = await make().listAnimals({ page: 2, page_size: 3, sort: "name", order: "asc" });
    expect(p2.items).toHaveLength(3);
    expect(p2.page).toBe(2);
  });
});

describe("contract rules", () => {
  it("new animals are never given invented predictions", async () => {
    const c = make();
    const a = await c.createAnimal({
      name: "New",
      intake_date: "2026-11-20",
      intake: { species: "Dog", intake_type: "", intake_condition: null, sex_at_intake: null, breed_at_intake: " ", color_at_intake: null, age_days_approx: null },
    });
    expect(a.days_in_shelter).toBe(8);
    expect(a.intake.intake_type).toBeNull(); // "" normalised to null
    expect(a.intake.breed_at_intake).toBeNull();
    expect(a.predictions.adoption_30d).toMatchObject({ status: "not_available", reason: MOCK_REASON, p_adopt_next30: null });
    expect(a.predictions.breed.status).toBe("no_photo");
  });

  it("animals over 60 days are outside the model window", async () => {
    const c = make();
    const a = await c.createAnimal({
      name: "Old",
      intake_date: "2026-09-01",
      intake: { species: "Cat", intake_type: null, intake_condition: null, sex_at_intake: null, breed_at_intake: null, color_at_intake: null, age_days_approx: null },
    });
    expect(a.days_in_shelter).toBe(88);
    expect(a.predictions.adoption_30d.status).toBe("outside_model_window");
    expect(a.predictions.remaining_stay.status).toBe("outside_model_window");
  });

  it("exiting keeps the last values as not_available / animal_exited and blocks a second exit", async () => {
    const c = make();
    const a = await c.updateAnimal("an_1003", { status: "exited", exit_date: "2026-11-28" });
    expect(a.status).toBe("exited");
    expect(a.predictions.adoption_30d).toMatchObject({ status: "not_available", reason: "animal_exited", p_adopt_next30: 0.243357 });
    await expect(c.updateAnimal("an_1003", { status: "exited", exit_date: "2026-11-28" })).rejects.toMatchObject({ status: 409 });
  });

  it("rejects bad uploads with 415 / 413 and sets the first photo as cover", async () => {
    const c = make();
    await expect(c.uploadPhoto("an_1003", new File(["x"], "a.gif", { type: "image/gif" }))).rejects.toMatchObject({ status: 415 });
    const big = new File([new Uint8Array(8 * 1024 * 1024 + 1)], "big.jpg", { type: "image/jpeg" });
    await expect(c.uploadPhoto("an_1003", big)).rejects.toMatchObject({ status: 413 });
    const photo = await c.uploadPhoto("an_1003", new File(["x"], "a.jpg", { type: "image/jpeg" }));
    const a = await c.getAnimal("an_1003");
    expect(a.cover_photo_id).toBe(photo.photo_id);
    expect(a.predictions.photo_score.status).toBe("not_available");
  });

  it("returns 404 with the contract error shape", async () => {
    const err = await make().getAnimal("nope").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 404, code: "not_found" });
  });
});
