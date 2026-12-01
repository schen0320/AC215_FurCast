// src/types/intake.ts
// Data model of the New Intake page: the whole flow fills in one draft (IntakeDraft)
// v2: photos live on the BFF (intakeId); model results come from /photos/rate and /estimate.

import type { AgeUnit } from "@/config/rules";
import type {
  AgeGroup,
  EstimateResponse,
  PhotoScore,
  SexAtIntake,
  Species,
  Vaccination,
  YesNoUnknown,
} from "@/types/api";

export type { YesNoUnknown };
export type VaccinationStatus = Vaccination;

// ---------- Step 1: photos ----------

export interface IntakePhoto {
  id: string; // photoId from the BFF
  fileName: string;
  previewUrl: string; // URL returned by the BFF
  rating: PhotoScore | null; // Pawpularity; null = not rated yet
}

// ---------- Step 2: attributes (staff-editable; model/rule originals stay in `estimate`) ----------

export interface IntakeAttributes {
  species: Species | null;
  speciesSource: "rule" | "staff";
  breedAtIntake: string; // Austin vocabulary; "" = unknown
  breedSource: "rule" | "staff" | null; // rule = prefilled from the D2 map
  isMixed: boolean; // staff decision
  ageValue: string; // "" = unknown
  ageUnit: AgeUnit;
  ageGroup: AgeGroup | ""; // "" = not set
  ageGroupSource: "rule" | "staff" | null; // rule = derived from the age; staff = chosen in the dropdown
  colorAtIntake: string; // "" = unknown
}

// ---------- Step 3: profile fields ----------

export interface ProfileDetails {
  name: string;
  sexAtIntake: SexAtIntake | ""; // "" = not recorded (sent as null)
  intakeDate: string; // "2026-10-15" (America/Chicago)
  intakeType: string; // "" = unknown
  intakeCondition: string; // "" = unknown
  spayedNeutered: boolean | null; // stored, not a model input
  vaccination: VaccinationStatus;
  goodWithKids: YesNoUnknown;
  goodWithDogs: YesNoUnknown;
  goodWithCats: YesNoUnknown;
  specialNeeds: string;
  behaviorNotes: string;
}

// ---------- The whole draft ----------

// 0 = no step completed; 5 = all done (published)
export type CompletedStep = 0 | 1 | 2 | 3 | 4 | 5;

export interface IntakeDraft {
  id: string;
  intakeId: string | null; // BFF draft id (POST /intakes)
  photos: IntakePhoto[];
  coverPhotoId: string | null;
  aiSuggestedCoverId: string | null; // highest Pawpularity, to compare with the staff's choice

  // Model/rule output (never edited) vs the staff-editable attributes
  estimate: EstimateResponse | null;
  attributes: IntakeAttributes | null;

  profile: ProfileDetails;

  templateDescription: string | null; // last generated text (legacy field name for saved drafts)
  generatedDescriptionSource?: "llm" | "template" | null;
  descriptionProof?: string | null; // BFF attestation for this exact AI draft
  description: string; // staff-edited version

  completedStep: CompletedStep;
  publishedAnimalId: string | null;
  editingAnimalId: string | null; // set when the intake page is used to edit an existing animal
  updatedAt: string;
}

export type StepStatus = "locked" | "active" | "completed";
