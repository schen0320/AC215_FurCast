// src/config/rules.ts
// Rule tables shared with the BFF — must match docs/ms4/backend_api_contract.md Appendix A–F
// (approved 2026-11-28; Appendix E photo tips: awaiting owner reply). Every value produced
// from these tables is labelled source: "rule" (or "template") in the UI.

import type { AgeGroup, Species } from "@/types/api";

// ---------- A. oxford_species_v1 ----------
// Official Oxford-IIIT Pet annotations (list.txt SPECIES: 1 = Cat, 2 = Dog). Exact class_names.json strings.
export const OXFORD_SPECIES_RULE_ID = "oxford_species_v1";
export const OXFORD_CAT_CLASSES = [
  "Abyssinian", "Bengal", "Birman", "Bombay", "British_Shorthair", "Egyptian_Mau",
  "Maine_Coon", "Persian", "Ragdoll", "Russian_Blue", "Siamese", "Sphynx",
] as const;
export const OXFORD_DOG_CLASSES = [
  "american_bulldog", "american_pit_bull_terrier", "basset_hound", "beagle", "boxer", "chihuahua",
  "english_cocker_spaniel", "english_setter", "german_shorthaired", "great_pyrenees", "havanese",
  "japanese_chin", "keeshond", "leonberger", "miniature_pinscher", "newfoundland", "pomeranian", "pug",
  "saint_bernard", "samoyed", "scottish_terrier", "shiba_inu", "staffordshire_bull_terrier",
  "wheaten_terrier", "yorkshire_terrier",
] as const;

// ---------- B. oxford_to_austin_breed_v1 (D2) ----------
// Exact name matches only; prefill only when the breed assessment is "candidate".
export const AUSTIN_BREED_RULE_ID = "oxford_to_austin_breed_v1";
export const OXFORD_TO_AUSTIN_BREED: Readonly<Record<string, string>> = {
  american_bulldog: "American Bulldog",
  american_pit_bull_terrier: "American Pit Bull Terrier",
  beagle: "Beagle",
  boxer: "Boxer",
  great_pyrenees: "Great Pyrenees",
  Siamese: "Siamese",
  yorkshire_terrier: "Yorkshire Terrier",
};

// ---------- C. suggestion rules (D3) ----------
export const SUGGESTION_RULES = {
  no_photo_v1: { message: "Add a photo so adopters can see {name}.", actionLabel: "Add photo" },
  cover_not_highest_v1: { message: "Another photo scored higher than the current cover.", actionLabel: "Change cover" },
  no_description_v1: { message: "Add a description to {name}'s profile.", actionLabel: "Add description" },
  confirm_breed_v1: {
    message: "The breed model flagged this breed as uncertain. Please confirm {name}'s breed.",
    actionLabel: "Confirm breed",
  },
  missing_model_inputs_v1: {
    message: "Some intake details are unknown ({fields}); adding them can make predictions more specific.",
    actionLabel: "Complete intake details",
  },
} as const;
export type SuggestionRuleId = keyof typeof SUGGESTION_RULES;
// Values that count as "missing" for missing_model_inputs_v1 ("Unknown" sex is a valid category).
export const MISSING_MARKERS: readonly (string | null)[] = [null, "__MISSING__"];

// ---------- D. age ----------
export const AGE_DAYS_RULE_ID = "age_days_v2";
export const DAYS_PER_YEAR = 365;
export const DAYS_PER_MONTH = 30;
// Staff enter one number with a unit; converted to whole days
export type AgeUnit = "years" | "months" | "days";
export const DAYS_PER_AGE_UNIT: Record<AgeUnit, number> = { years: DAYS_PER_YEAR, months: DAYS_PER_MONTH, days: 1 };
export const AGE_GROUP_RULE_ID = "age_group_v1";
// Current age in days = ageDaysApprox + daysInShelter. Upper bounds are exclusive.
export const AGE_GROUP_CUTOFFS: { group: "Young" | "Adult" | "Senior" | "Baby"; minDays: number }[] = [
  { group: "Baby", minDays: 0 }, // Puppy (dog) / Kitten (cat)
  { group: "Young", minDays: 180 },
  { group: "Adult", minDays: 365 },
  { group: "Senior", minDays: 2555 },
];
export const AGE_GROUP_HINTS: Record<AgeGroup, string> = {
  Puppy: "under 6 mo",
  Kitten: "under 6 mo",
  Young: "6 mo–1 yr",
  Adult: "1–7 yrs",
  Senior: "7+ yrs",
};
export const AGE_GROUP_NOTE =
  "Simplified grouping for display only; the age at which an animal is considered senior differs by species and size.";
export const babyGroup = (species: Species | null): AgeGroup => (species === "Cat" ? "Kitten" : "Puppy");

// ---------- G. common coat colors (dropdown) ----------
// The 10 most frequent color_at_intake values in the Austin training split (7,398 intakes in
// results/austin_los/austin_current_competing; together 80.8%). Other colors: "Other…" + free text.
export const COMMON_COAT_COLORS = [
  "Black", "Brown Tabby", "White", "Orange Tabby", "Blue", "Brown", "Tan", "Calico", "Torbie", "Tortoiseshell",
] as const;

// ---------- E. photo tips (template text; awaiting owner reply) ----------
export const PHOTO_TIPS_RULE_ID = "photo_tips_v1";
export const PHOTO_TIPS = [
  "Use natural light or a bright room; avoid flash glare.",
  "Hold the camera at the animal's eye level.",
  "Use a plain, uncluttered background.",
  "Keep the animal's face in focus and fill most of the frame.",
  "Take several photos; FurCast suggests the highest-scoring one as the cover.",
] as const;

// ---------- cover suggestion (contract §4.3) ----------
export const COVER_RULE_ID = "cover_highest_photo_score_v1";

// ---------- description template ----------
export const DESCRIPTION_TEMPLATE_ID = "description_template_v1";

// ---------- F. display / monitoring ----------
export const MONITORING = {
  servicesCacheMinutes: 5,
  pAdoptBins: [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
  remainingStayBins: [0, 10, 20, 30, 40, 50, 60, 70, 80, 90],
  photoScoreBins: [1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
  feedbackRecentDays: 30,
} as const;
