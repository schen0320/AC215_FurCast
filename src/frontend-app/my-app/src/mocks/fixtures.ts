// src/mocks/fixtures.ts
// Seed data for mock mode (VITE_USE_MOCK=true). Every number has a stated source:
//
// - Austin (lgbm / cox_cs): ONLY the four real Cloud Run results in MS3 README §2.4, all for the
//   intake record in src/deploy/cloud-run/austin/sample_request.json (Dog, Stray, condition
//   unknown, Male, American Pit Bull Terrier, White, 730 days). That is why the seeded dogs share
//   this intake record. Caveat: the real requests used intake_month = 3; seed intake dates are set
//   relative to today so days_in_shelter matches, so the shown intake month can differ.
// - Pawpularity: REAL_PAWPULARITY is the real MS2 CLI output
//   (docs/evidence/ms2/pawpularity-20261022/logs/prediction-success.log). All other photo scores
//   below are FIXTURE values (not model outputs), marked FIXTURE_PHOTO_SCORES.
// - Breed: real model outputs from breedFixtures.ts (for evaluation images, not these photos).
// - Animals without real Austin values get honest statuses (model_error / outside_model_window).

export const SAMPLE_RECORD = {
  species: "Dog",
  intakeType: "Stray",
  intakeCondition: null,
  sexAtIntake: "Male",
  breedAtIntake: "American Pit Bull Terrier",
  colorAtIntake: "White",
  ageDaysApprox: 730,
} as const;

export interface AustinResult {
  p: number;
  estimatedDays: number | null;
  lowerBoundDays: number | null;
}

// README §2.4 (d=14 full precision from README §5.1)
export const REAL_AUSTIN_RESULTS: Record<0 | 14 | 30 | 60, AustinResult> = {
  0: { p: 0.218804, estimatedDays: 28, lowerBoundDays: null },
  14: { p: 0.25959706954006706, estimatedDays: 47, lowerBoundDays: null },
  30: { p: 0.243357, estimatedDays: 46, lowerBoundDays: null },
  60: { p: 0.229983, estimatedDays: null, lowerBoundDays: 30 },
};

export const PAWPULARITY_MEANING = "Estimated photo/profile engagement; not adoption probability.";
export const REAL_PAWPULARITY = 41.17948804694;
// FIXTURE values (not model outputs) so that several photos can be ranked in the UI.
export const FIXTURE_PHOTO_SCORES = [33.4, 52.7, 28.9, 47.5, 38.1, 60.2, 44.6, 25.3];

export interface SeedAnimal {
  id: string;
  name: string;
  d: number;
  intake: {
    species: "Dog" | "Cat";
    intakeType: string | null;
    intakeCondition: string | null;
    sexAtIntake: "Female" | "Male" | "Unknown" | null;
    breedAtIntake: string | null;
    colorAtIntake: string | null;
    ageDaysApprox: number | null;
  };
  austin:
    | { kind: "real"; d: 0 | 14 | 30 | 60 }
    | { kind: "retained_error"; d: 0 | 14 | 30 | 60; reason: string }
    | { kind: "error"; reason: string };
  photos: { url: string; score: number | "real" | null; scoreReason?: string }[];
  breedFixture: number | null; // index into BREED_FIXTURES
  breedConfirmed?: boolean;
  isMixed: boolean;
  description: string;
  featured: boolean;
  profile: Record<string, unknown>;
  staffSuggestion?: string;
}

export const SEED_ANIMALS: SeedAnimal[] = [
  {
    id: "4810", name: "Luna", d: 14, intake: { ...SAMPLE_RECORD },
    austin: { kind: "real", d: 14 },
    // two photos: the second scores higher than the cover → cover_not_highest_v1
    photos: [{ url: "/animals/4810.jpg", score: "real" }, { url: "/animals/4902.jpg", score: FIXTURE_PHOTO_SCORES[1] }],
    breedFixture: 0, isMixed: true, description: "", featured: false,
    profile: { goodWithKids: "yes", behaviorNotes: "Playful, walks well on a leash." },
    staffSuggestion: "Ask the foster team for a short video.",
  },
  {
    id: "3987", name: "Bruno", d: 60, intake: { ...SAMPLE_RECORD },
    austin: { kind: "real", d: 60 },
    photos: [{ url: "/animals/3987.jpg", score: FIXTURE_PHOTO_SCORES[0] }],
    breedFixture: 3, isMixed: false, // uncertain breed, not confirmed → confirm_breed_v1
    description: "Bruno is a calm, gentle dog who loves long walks.", featured: true, profile: { spayedNeutered: true },
  },
  {
    id: "4122", name: "Biscuit", d: 30, intake: { ...SAMPLE_RECORD },
    austin: { kind: "real", d: 30 },
    photos: [{ url: "/animals/4122.jpg", score: FIXTURE_PHOTO_SCORES[3] }],
    breedFixture: 1, isMixed: false,
    description: "Biscuit is a friendly senior who is house-trained.", featured: false, profile: {},
  },
  {
    id: "4944", name: "Sunny", d: 0, intake: { ...SAMPLE_RECORD },
    austin: { kind: "real", d: 0 },
    photos: [{ url: "/animals/4944.jpg", score: FIXTURE_PHOTO_SCORES[5] }],
    breedFixture: 2, isMixed: false,
    description: "Sunny just arrived and is full of energy.", featured: false, profile: {},
  },
  {
    id: "4902", name: "Pepper", d: 15, intake: { ...SAMPLE_RECORD },
    austin: { kind: "retained_error", d: 14, reason: "timeout" },
    photos: [{ url: "/animals/4733.jpg", score: null, scoreReason: "upstream_503" }],
    breedFixture: 0, isMixed: false,
    description: "Pepper loves fetch.", featured: false, profile: {},
  },
  {
    id: "4309", name: "Shadow", d: 75,
    intake: { species: "Cat", intakeType: "Owner Surrender", intakeCondition: "Normal", sexAtIntake: "Male", breedAtIntake: "Domestic Shorthair", colorAtIntake: "Black", ageDaysApprox: 1095 },
    austin: { kind: "error", reason: "days_in_shelter_gt_60" }, // becomes outside_model_window
    photos: [{ url: "/animals/4309.jpg", score: FIXTURE_PHOTO_SCORES[2] }],
    breedFixture: 6, isMixed: true,
    description: "Shadow is a quiet cat who likes sunny windows.", featured: false, profile: {},
  },
  {
    id: "4911", name: "Mochi", d: 3,
    intake: { species: "Cat", intakeType: "Stray", intakeCondition: null, sexAtIntake: "Unknown", breedAtIntake: null, colorAtIntake: null, ageDaysApprox: null },
    austin: { kind: "error", reason: "timeout" }, // first call failed, no previous value
    photos: [{ url: "/animals/4911.jpg", score: FIXTURE_PHOTO_SCORES[4] }],
    breedFixture: 7, isMixed: false, description: "", featured: false, profile: {},
  },
  {
    id: "4056", name: "Oliver", d: 70,
    intake: { species: "Cat", intakeType: "Stray", intakeCondition: "Normal", sexAtIntake: "Male", breedAtIntake: "Domestic Shorthair", colorAtIntake: "Orange Tabby", ageDaysApprox: 400 },
    austin: { kind: "error", reason: "days_in_shelter_gt_60" },
    photos: [], breedFixture: null, isMixed: false,
    description: "Oliver is a curious young cat.", featured: false, profile: {},
  },
];

export const SEED_SHELTER = {
  name: "Riverside Shelter",
  address: null,
  phone: null,
  email: null,
  openingHours: null,
  website: null,
  description: null,
};
