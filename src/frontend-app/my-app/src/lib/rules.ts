// src/lib/rules.ts
// Pure functions over src/config/rules.ts. Used by the UI and by the mock BFF.

import type { AgeGroup, BreedAssessment, BreedModelResult, EstimateResponse, Species } from "@/types/api";
import {
  AGE_GROUP_CUTOFFS,
  DAYS_PER_AGE_UNIT,
  DAYS_PER_YEAR,
  type AgeUnit,
  MISSING_MARKERS,
  OXFORD_CAT_CLASSES,
  OXFORD_DOG_CLASSES,
  OXFORD_TO_AUSTIN_BREED,
  AUSTIN_BREED_RULE_ID,
  OXFORD_SPECIES_RULE_ID,
  babyGroup,
} from "@/config/rules";
import { formatOxfordBreed } from "@/lib/predictionDisplay";

// A. species from the breed model's top-1 Oxford class (null if the class is not in the table)
export function speciesFromOxfordClass(oxfordClass: string | null | undefined): Species | null {
  if (!oxfordClass) return null;
  if ((OXFORD_CAT_CLASSES as readonly string[]).includes(oxfordClass)) return "Cat";
  if ((OXFORD_DOG_CLASSES as readonly string[]).includes(oxfordClass)) return "Dog";
  return null;
}

// B. Austin breed for an Oxford class; prefill only when the assessment is "candidate"
export function austinBreedFor(
  oxfordClass: string | null | undefined,
  assessment: Pick<BreedAssessment, "status"> | null
): { value: string; prefill: boolean } | null {
  if (!oxfordClass) return null;
  const value = OXFORD_TO_AUSTIN_BREED[oxfordClass];
  if (!value) return null;
  return { value, prefill: assessment?.status === "candidate" };
}

// A + B applied to a breed model result. The BFF's /estimate leaves speciesFromBreed and
// austinBreedSuggestion empty, so the frontend derives them from the top-1 class (same rules as the mock).
export function estimateFromBreedModel(breedModel: BreedModelResult): EstimateResponse {
  const top = breedModel.predictions?.[0]?.breed ?? null;
  const mapped = austinBreedFor(top, breedModel.assessment);
  const basedOn = "breedModel.predictions[0].breed";
  return {
    breedModel,
    speciesFromBreed: { value: speciesFromOxfordClass(top), sourceInfo: { source: "rule", ruleId: OXFORD_SPECIES_RULE_ID, basedOn } },
    austinBreedSuggestion: mapped ? { ...mapped, sourceInfo: { source: "rule", ruleId: AUSTIN_BREED_RULE_ID, basedOn } } : null,
  };
}

// Breed prefilled in step 2: the breed model's top-1 class, as its exact Austin name when one exists
// (e.g. "Beagle") and otherwise as a readable Oxford name (e.g. "Ragdoll"). Prefilled even when the
// model is uncertain; staff confirm or change it.
export function modelBreed(e: EstimateResponse | null): string | null {
  const top = e?.breedModel.predictions?.[0]?.breed;
  if (!top) return null;
  return e.austinBreedSuggestion?.value ?? formatOxfordBreed(top);
}

// D. one number + unit → approximate age in days (blank → null; invalid → NaN)
export function ageDaysFromValue(value: string | null | undefined, unit: AgeUnit): number | null {
  const v = (value ?? "").trim();
  if (v === "") return null;
  const n = Number(v);
  if (!Number.isFinite(n) || n < 0) return Number.NaN;
  return Math.round(n * (DAYS_PER_AGE_UNIT[unit] ?? DAYS_PER_YEAR));
}

// Inverse for editing: show stored days in the largest unit that represents them exactly
export function ageValueFromDays(days: number | null): { value: string; unit: AgeUnit } {
  if (days === null) return { value: "", unit: "years" };
  if (days > 0 && days % DAYS_PER_YEAR === 0) return { value: String(days / DAYS_PER_YEAR), unit: "years" };
  if (days > 0 && days % DAYS_PER_AGE_UNIT.months === 0) return { value: String(days / DAYS_PER_AGE_UNIT.months), unit: "months" };
  return { value: String(days), unit: "days" };
}

// D. display-only age group from age in days today
export function ageGroupFromDays(ageDaysToday: number | null, species: Species | null): AgeGroup | null {
  if (ageDaysToday === null || !Number.isFinite(ageDaysToday) || ageDaysToday < 0) return null;
  let group: (typeof AGE_GROUP_CUTOFFS)[number]["group"] = "Baby";
  for (const c of AGE_GROUP_CUTOFFS) if (ageDaysToday >= c.minDays) group = c.group;
  return group === "Baby" ? babyGroup(species) : group;
}

// C. missing_model_inputs_v1: which model inputs are missing (null or "__MISSING__")
export function missingModelInputs(input: Record<string, unknown>): string[] {
  const labels: Record<string, string> = {
    ageDaysApprox: "age",
    intakeType: "intake type",
    intakeCondition: "intake condition",
    sexAtIntake: "sex",
    breedAtIntake: "breed",
    colorAtIntake: "color",
  };
  return Object.keys(labels).filter((k) => MISSING_MARKERS.includes((input[k] ?? null) as string | null)).map((k) => labels[k]);
}

// Highest-scoring photo id among ok scores (ties → earliest in the given order)
export function highestScoringPhoto(photos: { id: string; score: number | null }[]): string | null {
  let best: { id: string; score: number } | null = null;
  for (const p of photos) {
    if (p.score === null) continue;
    if (!best || p.score > best.score) best = { id: p.id, score: p.score };
  }
  return best?.id ?? null;
}
