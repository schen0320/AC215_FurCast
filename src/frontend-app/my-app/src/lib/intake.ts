// src/lib/intake.ts
// Intake helpers: labels, empty draft, step status, and the form → AnimalCreate mapping.

import type { AnimalCreate, IntakeRecord, Profile, Vaccination, YesNoUnknown } from "@/api/types";
import type { AgeUnit, CompletedStep, IntakeDraft, IntakeRecordForm, ProfileDetails, StepStatus } from "@/types/intake";
import { validateAnimalCreate } from "@/api/validation";
import { todayInChicago } from "@/lib/chicagoDate";

// ---------- labels ----------

export const VACCINATION_LABELS: Record<NonNullable<Vaccination>, string> = {
  fully: "Fully Vaccinated",
  partial: "Partially Vaccinated",
  none: "Not Vaccinated",
  unknown: "Unknown",
};

export const YES_NO_UNKNOWN_LABELS: Record<NonNullable<YesNoUnknown>, string> = {
  yes: "Yes",
  no: "No",
  unknown: "Unknown",
};

// ---------- steps ----------

export const INTAKE_STEPS = [
  { step: 1, title: "Intake Record (model inputs)", summaryLabel: "Intake record" },
  { step: 2, title: "Profile Details", summaryLabel: "Profile details" },
  { step: 3, title: "Description", summaryLabel: "Description" },
  { step: 4, title: "Review & Register", summaryLabel: "Review & register" },
  { step: 5, title: "Photos", summaryLabel: "Photos" },
] as const;

export function getStepStatus(step: number, completedStep: CompletedStep): StepStatus {
  if (step <= completedStep) return "completed";
  if (step === completedStep + 1) return "active";
  return "locked";
}

// ---------- empty draft ----------

export function createEmptyDraft(): IntakeDraft {
  return {
    id: `draft-${Date.now()}`,
    record: {
      name: "",
      intakeDate: todayInChicago(),
      species: "",
      intakeType: "",
      intakeCondition: "",
      sexAtIntake: "",
      breedAtIntake: "",
      colorAtIntake: "",
      ageValue: "",
      ageUnit: "years",
    },
    profile: {
      spayedNeutered: null,
      vaccination: "unknown",
      goodWithKids: "unknown",
      goodWithDogs: "unknown",
      goodWithCats: "unknown",
      specialNeeds: "",
      behaviorNotes: "",
    },
    templateDescription: null,
    description: "",
    completedStep: 0,
    registeredAnimalId: null,
    updatedAt: new Date().toISOString(),
  };
}

// ---------- age ----------

const DAYS_PER_UNIT: Record<AgeUnit, number> = { days: 1, months: 30.44, years: 365.25 };

// "" → null (unknown); invalid text → NaN (rejected by validation); otherwise whole days
export function ageToDays(value: string, unit: AgeUnit): number | null {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  if (!Number.isFinite(n)) return Number.NaN;
  return n < 0 ? n : Math.round(n * DAYS_PER_UNIT[unit]);
}

// ---------- form → API ----------

const orNull = (s: string) => (s.trim() === "" ? null : s.trim());

export function formToIntakeRecord(f: IntakeRecordForm): IntakeRecord {
  return {
    species: f.species as IntakeRecord["species"],
    intake_type: orNull(f.intakeType),
    intake_condition: orNull(f.intakeCondition),
    sex_at_intake: f.sexAtIntake === "" ? null : f.sexAtIntake,
    breed_at_intake: orNull(f.breedAtIntake),
    color_at_intake: orNull(f.colorAtIntake),
    age_days_approx: ageToDays(f.ageValue, f.ageUnit),
  };
}

export function profileToApi(p: ProfileDetails, description: string): Profile {
  return {
    spayed_neutered: p.spayedNeutered,
    vaccination: p.vaccination,
    good_with_kids: p.goodWithKids,
    good_with_dogs: p.goodWithDogs,
    good_with_cats: p.goodWithCats,
    special_needs: orNull(p.specialNeeds),
    behavior_notes: orNull(p.behaviorNotes),
    description: orNull(description),
  };
}

export function draftToAnimalCreate(d: IntakeDraft): AnimalCreate {
  return {
    name: d.record.name.trim(),
    intake_date: d.record.intakeDate,
    intake: formToIntakeRecord(d.record),
    profile: profileToApi(d.profile, d.description),
  };
}

// Form field → message, using the SAME validator as the (mock) BFF
const FIELD_MESSAGES: Record<string, [keyof IntakeRecordForm, string]> = {
  name: ["name", "Name is required (max 100 characters)."],
  intake_date: ["intakeDate", "Enter a valid intake date that is not in the future."],
  "intake.species": ["species", "Choose Dog or Cat."],
  "intake.intake_type": ["intakeType", "Max 100 characters."],
  "intake.intake_condition": ["intakeCondition", "Max 100 characters."],
  "intake.sex_at_intake": ["sexAtIntake", "Choose Female, Male, Unknown, or leave blank."],
  "intake.breed_at_intake": ["breedAtIntake", "Max 100 characters."],
  "intake.color_at_intake": ["colorAtIntake", "Max 100 characters."],
  "intake.age_days_approx": ["ageValue", "Age must be a number ≥ 0, or leave blank if unknown."],
};

export type RecordErrors = Partial<Record<keyof IntakeRecordForm, string>>;

export function validateRecordForm(f: IntakeRecordForm, today = todayInChicago()): RecordErrors {
  const body: AnimalCreate = { name: f.name, intake_date: f.intakeDate, intake: formToIntakeRecord(f) };
  const errors: RecordErrors = {};
  for (const path of validateAnimalCreate(body, today)) {
    const entry = FIELD_MESSAGES[path];
    if (entry) errors[entry[0]] = entry[1];
  }
  return errors;
}

// ---------- description template (deterministic; no AI model) ----------

export function draftDescriptionFromTemplate(d: IntakeDraft): string {
  const r = d.record;
  const name = r.name.trim() || "This friend";
  const species = r.species ? r.species.toLowerCase() : "pet";
  const they = r.sexAtIntake === "Male" ? "He" : r.sexAtIntake === "Female" ? "She" : "They";
  const breed = r.breedAtIntake.trim();
  const noun = `${breed ? `${breed} ` : ""}${species}`;
  const article = /^[aeiou]/i.test(noun) ? "an" : "a";
  const sentences = [`Meet ${name}! ${they === "They" ? "They are" : `${they} is`} ${article} ${noun} looking for a home.`];
  if (d.profile.behaviorNotes.trim()) sentences.push(`Staff describe ${name} as: ${d.profile.behaviorNotes.trim()}`);
  const goodWith = [
    d.profile.goodWithKids === "yes" && "kids",
    d.profile.goodWithDogs === "yes" && "other dogs",
    d.profile.goodWithCats === "yes" && "cats",
  ].filter(Boolean);
  if (goodWith.length) sentences.push(`${they} has done well with ${goodWith.join(" and ")}.`.replace("They has", "They have"));
  return sentences.join(" ");
}
