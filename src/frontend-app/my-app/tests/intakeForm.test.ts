// Intake form ↔ Austin PredictionInput consistency.
// Field names and constraints are read from src/model-deploy/austin_los/prediction_schema.py.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { createEmptyDraft, ageToDays, formToIntakeRecord, validateRecordForm, draftToAnimalCreate } from "@/lib/intake";
import { monthOf, daysBetween } from "@/lib/chicagoDate";
import { INTAKE_CONDITIONS, INTAKE_TYPES, SEXES_AT_INTAKE } from "@/lib/austinVocabulary";
import type { IntakeRecordForm } from "@/types/intake";
import { REPO_ROOT } from "./contractSchema";

const schemaSrc = readFileSync(resolve(REPO_ROOT, "src/model-deploy/austin_los/prediction_schema.py"), "utf8");
const predictionInput = schemaSrc.split("class PredictionInput")[1].split("class ")[0];
const pyFields = [...predictionInput.matchAll(/^\s{4}(\w+):/gm)].map((m) => m[1]).filter((f) => f !== "model_config");

const TODAY = "2026-11-28";
const valid: IntakeRecordForm = {
  ...createEmptyDraft().record,
  name: "Rex",
  intakeDate: "2026-11-14",
  species: "Dog",
  intakeType: "Stray",
  sexAtIntake: "Male",
  breedAtIntake: "American Pit Bull Terrier",
  colorAtIntake: "White",
  ageValue: "730",
  ageUnit: "days",
};

describe("form → PredictionInput", () => {
  it("covers exactly the PredictionInput fields (episode_id, intake_month, days_in_shelter derived)", () => {
    const record = formToIntakeRecord(valid);
    const sent = [...Object.keys(record), "episode_id", "intake_month", "days_in_shelter"].sort();
    expect(pyFields.length).toBe(10);
    expect(sent).toEqual([...pyFields].sort());
  });

  it("reproduces the README §2.2 sample record", () => {
    expect(formToIntakeRecord(valid)).toEqual({
      species: "Dog",
      intake_type: "Stray",
      intake_condition: null,
      sex_at_intake: "Male",
      breed_at_intake: "American Pit Bull Terrier",
      color_at_intake: "White",
      age_days_approx: 730,
    });
    expect(validateRecordForm(valid, TODAY)).toEqual({});
  });

  it("derives intake_month 1–12 and integer days_in_shelter from the Chicago date", () => {
    expect(monthOf("2026-03-01")).toBe(3);
    expect(monthOf("2026-12-31")).toBe(12);
    expect(daysBetween("2026-11-14", TODAY)).toBe(14);
  });

  it("blank fields become null (unknown), never empty strings", () => {
    const r = formToIntakeRecord({ ...valid, intakeType: "  ", colorAtIntake: "", sexAtIntake: "", ageValue: "" });
    expect(r).toMatchObject({ intake_type: null, color_at_intake: null, sex_at_intake: null, age_days_approx: null });
    expect(validateRecordForm({ ...valid, ageValue: "" }, TODAY)).toEqual({});
  });

  it("age: ≥ 0 or blank; converts units to whole days", () => {
    expect(ageToDays("2", "years")).toBe(731);
    expect(ageToDays("6", "months")).toBe(183);
    expect(ageToDays("0", "days")).toBe(0);
    expect(validateRecordForm({ ...valid, ageValue: "-1" }, TODAY)).toHaveProperty("ageValue");
    expect(validateRecordForm({ ...valid, ageValue: "abc" }, TODAY)).toHaveProperty("ageValue");
  });

  it("requires name, species (Dog/Cat) and a past-or-today intake date", () => {
    const errors = validateRecordForm({ ...valid, name: " ", species: "", intakeDate: "2026-11-29" }, TODAY);
    expect(Object.keys(errors).sort()).toEqual(["intakeDate", "name", "species"]);
    expect(validateRecordForm({ ...valid, intakeDate: "2026-02-30" }, TODAY)).toHaveProperty("intakeDate");
  });

  // feature_names.json is DVC-tracked (results/austin_los/austin_current_competing.dvc); skip if not pulled
  const featuresPath = resolve(REPO_ROOT, "results/austin_los/austin_current_competing/feature_names.json");
  it.skipIf(!existsSync(featuresPath))("dropdown values are the preprocessor categories (no invented values)", () => {
    const features: string[] = JSON.parse(readFileSync(featuresPath, "utf8"));
    for (const v of INTAKE_TYPES) expect(features).toContain(`cat__intake_type_${v}`);
    for (const v of INTAKE_CONDITIONS) expect(features).toContain(`cat__intake_condition_${v}`);
    for (const v of SEXES_AT_INTAKE) expect(features).toContain(`cat__sex_at_intake_${v}`);
  });

  it("builds a request body with no extra intake fields", () => {
    const body = draftToAnimalCreate({ ...createEmptyDraft(), record: valid });
    expect(Object.keys(body).sort()).toEqual(["intake", "intake_date", "name", "profile"]);
  });
});
