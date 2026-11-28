// src/types/intake.ts
// New Intake page draft. Step 1 holds exactly the PredictionInput-backed fields
// (contract §4.2); step 2 the non-model profile fields; step 3 the description.
// Photos are uploaded after registration (they need an animal_id).

import type { SexAtIntake, Species, Vaccination, YesNoUnknown } from "@/api/types";

export type AgeUnit = "days" | "months" | "years";

// Form state for step 1: strings as typed; converted by formToAnimalCreate()
export interface IntakeRecordForm {
  name: string;
  intakeDate: string; // YYYY-MM-DD (America/Chicago)
  species: Species | "";
  intakeType: string; // "" = unknown
  intakeCondition: string; // "" = unknown
  sexAtIntake: SexAtIntake | ""; // "" = unknown (null)
  breedAtIntake: string; // free text, "" = unknown
  colorAtIntake: string; // free text, "" = unknown
  ageValue: string; // "" = unknown
  ageUnit: AgeUnit;
}

export interface ProfileDetails {
  spayedNeutered: boolean | null;
  vaccination: NonNullable<Vaccination>;
  goodWithKids: NonNullable<YesNoUnknown>;
  goodWithDogs: NonNullable<YesNoUnknown>;
  goodWithCats: NonNullable<YesNoUnknown>;
  specialNeeds: string;
  behaviorNotes: string;
}

// 0 = nothing done … 4 = registered; step 5 (photos) is open after registration
export type CompletedStep = 0 | 1 | 2 | 3 | 4;

export interface IntakeDraft {
  id: string;
  record: IntakeRecordForm;
  profile: ProfileDetails;
  templateDescription: string | null; // last text produced by the template (not AI)
  description: string; // staff-edited version
  completedStep: CompletedStep;
  registeredAnimalId: string | null;
  updatedAt: string;
}

export type StepStatus = "locked" | "active" | "completed";
