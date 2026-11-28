// src/api/types.ts
// TypeScript types for the FurCast BFF API.
// Must match docs/ms4/openapi.yaml (contract v0.2) exactly — field names, nullability, enums.
// Mock fixtures are validated against openapi.yaml in tests (src/api/__tests__/contract.test.ts).

// ---------- Common ----------

export type IsoDate = string; // "YYYY-MM-DD" (America/Chicago calendar date)
export type IsoDateTime = string; // ISO 8601 with offset

export type ErrorCode =
  | "bad_request"
  | "not_found"
  | "conflict"
  | "payload_too_large"
  | "unsupported_media_type"
  | "validation_error"
  | "internal_error";

export interface ApiErrorBody {
  error: string;
  code: ErrorCode;
  fields?: string[]; // dotted paths, 422 only
}

// ---------- Health ----------

export interface DependencyState {
  last_status: "ok" | "error" | "unknown";
  last_checked_at: IsoDateTime | null;
}

export interface Health {
  status: "ok";
  time: IsoDateTime;
  dependencies: { austin: DependencyState; module_api: DependencyState };
}

// ---------- Intake (maps 1:1 to Austin PredictionInput) ----------

export type Species = "Dog" | "Cat";
export type SexAtIntake = "Female" | "Male" | "Unknown";

export interface IntakeRecord {
  species: Species;
  intake_type: string | null;
  intake_condition: string | null;
  sex_at_intake: SexAtIntake | null;
  breed_at_intake: string | null;
  color_at_intake: string | null;
  age_days_approx: number | null; // >= 0, days, at intake
}

export type IntakeRecordPatch = Partial<IntakeRecord>;

// ---------- Profile (non-model prototype fields; retention TBD) ----------

export type YesNoUnknown = "yes" | "no" | "unknown" | null;
export type Vaccination = "fully" | "partial" | "none" | "unknown" | null;

export interface Profile {
  spayed_neutered?: boolean | null;
  vaccination?: Vaccination;
  good_with_kids?: YesNoUnknown;
  good_with_dogs?: YesNoUnknown;
  good_with_cats?: YesNoUnknown;
  special_needs?: string | null;
  behavior_notes?: string | null;
  description?: string | null;
  is_featured_on_homepage?: boolean | null;
}

// ---------- Predictions ----------

export type PredictionStatus =
  | "ok"
  | "not_available"
  | "outside_model_window"
  | "no_photo"
  | "model_error";

interface PredictionCommon {
  status: PredictionStatus;
  reason: string | null; // e.g. animal_exited, days_in_shelter_gt_60, timeout, upstream_503
  computed_at: IsoDateTime | null;
}

export interface AdoptionPrediction extends PredictionCommon {
  model: "lgbm";
  p_adopt_next30: number | null; // [0,1]
  horizon_days: 30 | null;
  days_in_shelter: number | null; // the d these values were computed for
}

export interface RemainingStayPrediction extends PredictionCommon {
  model: "cox_cs";
  statistic: "median";
  endpoint: "any_exit";
  estimated_days: number | null;
  exceeds_prediction_window: boolean | null;
  lower_bound_days: number | null;
  days_in_shelter: number | null;
}

export interface BreedCandidate {
  breed: string; // Oxford-IIIT Pet class name, e.g. "american_pit_bull_terrier"
  probability: number;
}

export interface BreedAssessment {
  status: "candidate" | "uncertain";
  is_uncertain: boolean;
  requires_human_review: boolean;
  display_label: string | null;
  reason_codes: ("low_top1_confidence" | "small_top2_margin")[];
  top1_probability: number;
  top1_margin: number;
  policy: { version: string; min_top1_probability: number; min_top1_margin: number };
}

export interface BreedPrediction extends PredictionCommon {
  model: "efficientnet_b3";
  photo_id: string | null;
  model_version: string | null;
  dataset_version: string | null;
  predictions: BreedCandidate[] | null;
  assessment: BreedAssessment | null;
}

export interface PhotoScorePrediction extends PredictionCommon {
  model: "pawpularity_baseline_v1";
  photo_id: string | null;
  display_score_1_100: number | null;
  pawpularity_prediction_raw: number | null;
  meaning: string | null;
  population: "petfinder_my";
}

export interface Predictions {
  computed_for_date: IsoDate;
  days_in_shelter: number;
  adoption_30d: AdoptionPrediction;
  remaining_stay: RemainingStayPrediction;
  breed: BreedPrediction;
  photo_score: PhotoScorePrediction;
}

// ---------- Photo / Animal ----------

export interface Photo {
  photo_id: string;
  url: string;
  content_type: "image/jpeg" | "image/png";
  uploaded_at: IsoDateTime;
  breed: BreedPrediction;
  photo_score: PhotoScorePrediction;
}

export type AnimalStatus = "in_care" | "exited";

export interface Animal {
  animal_id: string;
  episode_id: string;
  name: string;
  status: AnimalStatus;
  exit_date: IsoDate | null;
  intake_date: IsoDate;
  intake: IntakeRecord;
  intake_month: number;
  days_in_shelter: number;
  photos: Photo[];
  cover_photo_id: string | null;
  profile: Profile | null;
  predictions: Predictions;
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}

export interface AnimalCreate {
  name: string;
  intake_date: IsoDate;
  intake: IntakeRecord;
  profile?: Profile | null;
}

export interface AnimalUpdate {
  name?: string;
  intake_date?: IsoDate;
  intake?: IntakeRecordPatch;
  cover_photo_id?: string | null;
  profile?: Profile;
  status?: "exited";
  exit_date?: IsoDate;
}

// ---------- List ----------

export type AnimalSortKey =
  | "name"
  | "days_in_shelter"
  | "p_adopt_next30"
  | "remaining_stay"
  | "photo_score"
  | "breed"
  | "intake_date";

export interface ListAnimalsParams {
  status?: "in_care" | "exited" | "all";
  species?: Species;
  q?: string;
  sort?: AnimalSortKey;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface AnimalList {
  items: Animal[];
  page: number;
  page_size: number;
  total: number;
  as_of_date: IsoDate;
}

export type RescoreTarget = "austin" | "breed" | "photo_score";

// ---------- Models ----------

export type ModelKey = "adoption_30d" | "remaining_stay" | "breed" | "photo_score";

export interface ModelInfo {
  key: ModelKey;
  model: string;
  question: string;
  serving: string;
  wandb_run: string | null;
  artifact_version?: string;
  training_data: string;
  population: string;
  validation: { split: string; metrics: Record<string, number> };
  limitations: string[];
  source: string;
}

export interface ModelCatalog {
  disclaimer: string;
  models: ModelInfo[];
}
