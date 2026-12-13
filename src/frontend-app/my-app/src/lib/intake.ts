// src/lib/intake.ts
// Intake helpers: labels, empty draft, step status, draft → PredictionInput

import type { AgeGroup, PredictionInput, SexAtIntake } from "@/types/api";
import type { CompletedStep, IntakeDraft, StepStatus, VaccinationStatus, YesNoUnknown } from "@/types/intake";
import { todayInChicago } from "@/lib/chicagoDate";
import { ageDaysFromValue, ageGroupFromDays } from "@/lib/rules";

// ---------- Display labels ----------

export const SEX_LABELS: Record<SexAtIntake, string> = {
  Female: "Female",
  Male: "Male",
  Unknown: "Unknown",
};

export const VACCINATION_LABELS: Record<VaccinationStatus, string> = {
  fully: "Fully Vaccinated",
  partial: "Partially Vaccinated",
  none: "Not Vaccinated",
  unknown: "Unknown",
};

export const YES_NO_UNKNOWN_LABELS: Record<YesNoUnknown, string> = { yes: "Yes", no: "No", unknown: "Unknown" };

// ---------- Step definitions (the prototype's 5 steps) ----------

export const INTAKE_STEPS = [
  { step: 1, title: "Upload Photos", summaryLabel: "Upload photos" },
  { step: 2, title: "Basic Info", summaryLabel: "Basic info" },
  { step: 3, title: "Profile Details", summaryLabel: "Profile details" },
  { step: 4, title: "Description Draft", summaryLabel: "Description draft" },
  { step: 5, title: "Review & Publish", summaryLabel: "Review & publish" },
] as const;

export function getStepStatus(step: number, completedStep: CompletedStep): StepStatus {
  if (step <= completedStep) return "completed";
  if (step === completedStep + 1) return "active";
  return "locked";
}

// ---------- Empty draft ----------

export function createEmptyDraft(): IntakeDraft {
  return {
    id: `draft-${Date.now()}`,
    intakeId: null,
    photos: [],
    coverPhotoId: null,
    aiSuggestedCoverId: null,
    estimate: null,
    attributes: null,
    profile: {
      name: "",
      sexAtIntake: "",
      intakeDate: todayInChicago(),
      intakeType: "",
      intakeCondition: "",
      spayedNeutered: null,
      vaccination: "unknown",
      goodWithKids: "unknown",
      goodWithDogs: "unknown",
      goodWithCats: "unknown",
      specialNeeds: "",
      behaviorNotes: "",
    },
    templateDescription: null,
    generatedDescriptionSource: null,
    descriptionProof: null,
    description: "",
    completedStep: 0,
    publishedAnimalId: null,
    editingAnimalId: null,
    updatedAt: new Date().toISOString(),
  };
}

// ---------- Age ----------

export function draftAgeDays(d: IntakeDraft): number | null {
  if (!d.attributes) return null;
  return ageDaysFromValue(d.attributes.ageValue, d.attributes.ageUnit);
}

// Age group derived from the entered age (rule age_group_v1); display only
export function derivedAgeGroup(d: IntakeDraft): AgeGroup | null {
  const days = draftAgeDays(d);
  return days === null || Number.isNaN(days) ? null : ageGroupFromDays(days, d.attributes?.species ?? null);
}

// Age group shown for the draft: the dropdown value (staff or rule-filled), else derived
export function draftAgeGroup(d: IntakeDraft): AgeGroup | null {
  return d.attributes?.ageGroup || derivedAgeGroup(d);
}

// ---------- Draft → PredictionInput (contract §6.1; unknown = null, the BFF converts it to "__MISSING__") ----------

const orNull = (s: string) => (s.trim() === "" ? null : s.trim());

export function draftToPredictionInput(d: IntakeDraft): PredictionInput {
  const a = d.attributes;
  const age = draftAgeDays(d);
  return {
    species: (a?.species ?? "Dog") as PredictionInput["species"], // publish is blocked when species is missing
    intakeType: orNull(d.profile.intakeType),
    intakeCondition: orNull(d.profile.intakeCondition),
    sexAtIntake: d.profile.sexAtIntake === "" ? null : d.profile.sexAtIntake,
    breedAtIntake: orNull(a?.breedAtIntake ?? ""),
    colorAtIntake: orNull(a?.colorAtIntake ?? ""),
    ageDaysApprox: age === null || Number.isNaN(age) ? null : age,
  };
}

// Pre-publish check: returns what is missing; an empty array means the draft can be published
export function getPublishBlockers(d: IntakeDraft): string[] {
  const missing: string[] = [];
  // A new intake needs a photo; an existing animal may be edited without one
  if (d.photos.length === 0 && !d.editingAnimalId) missing.push("at least one photo");
  if (!d.attributes?.species) missing.push("species");
  if (d.attributes && Number.isNaN(draftAgeDays(d))) missing.push("a valid age (or leave it blank)");
  if (!d.profile.name.trim()) missing.push("a name");
  if (!d.profile.intakeDate || d.profile.intakeDate > todayInChicago()) missing.push("a valid intake date");
  return missing;
}
