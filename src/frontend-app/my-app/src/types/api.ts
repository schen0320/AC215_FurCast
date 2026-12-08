// src/types/api.ts
// BFF API types — mirror docs/ms4/openapi.yaml (contract v0.3). Keep both in sync;
// tests validate mock responses against openapi.yaml.

export type IsoDate = string; // "2026-11-28" (America/Chicago calendar date)
export type IsoDateTime = string;

// ---------- provenance (contract §3.2) ----------

export type SourceType = "model" | "rule" | "staff" | "template" | "llm";
export type Population = "austin_animal_center" | "petfinder_my" | "oxford_iiit_pet";

export interface SourceInfo {
  source: SourceType;
  model?: string | null;
  modelVersion?: string | null;
  population?: Population | null;
  computedAt?: IsoDateTime | null;
  ruleId?: string | null;
  basedOn?: string | null;
  updatedAt?: IsoDateTime | null;
}

// ---------- errors (contract §3.1) ----------

export type ErrorCode =
  | "INVALID_PARAMETER"
  | "BAD_IMAGE"
  | "UNAUTHORIZED"
  | "WORKSPACE_REQUIRED"
  | "OWNER_REQUIRED"
  | "INVITE_UNAVAILABLE"
  | "VERSION_CONFLICT"
  | "INVALID_CREDENTIALS"
  | "ANIMAL_NOT_FOUND"
  | "SUGGESTION_NOT_FOUND"
  | "INTAKE_NOT_FOUND"
  | "PHOTO_NOT_FOUND"
  | "SUGGESTION_CONFLICT"
  | "INTAKE_ALREADY_PUBLISHED"
  | "ANIMAL_ALREADY_EXITED"
  | "PAYLOAD_TOO_LARGE"
  | "UNSUPPORTED_MEDIA_TYPE"
  | "VALIDATION_ERROR"
  | "INTERNAL_ERROR";

export interface ApiErrorBody {
  error: { code: ErrorCode; message: string; fields?: string[] };
  suggestion?: Suggestion; // only on SUGGESTION_CONFLICT
}

// ---------- shared enums ----------

export type Species = "Dog" | "Cat";
export type SexAtIntake = "Female" | "Male" | "Unknown";
export type AgeGroup = "Puppy" | "Kitten" | "Young" | "Adult" | "Senior";
export type YesNoUnknown = "yes" | "no" | "unknown";
export type Vaccination = "fully" | "partial" | "none" | "unknown";
export type PredictionStatus = "ok" | "not_available" | "outside_model_window" | "no_photo" | "model_error";

// ---------- predictions (contract §5.2) ----------

export interface PhotoScore {
  status: PredictionStatus;
  reason: string | null;
  photoId?: string | null;
  displayScore: number | null; // module display_score_1_100
  rawScore: number | null; // module pawpularity_prediction_raw
  meaning: string | null;
  sourceInfo: SourceInfo;
}

export interface BreedCandidate {
  breed: string; // Oxford-IIIT class name
  probability: number;
}

export interface BreedAssessment {
  status: "candidate" | "uncertain";
  isUncertain: boolean;
  requiresHumanReview: boolean;
  displayLabel: string | null;
  reasonCodes: ("low_top1_confidence" | "small_top2_margin")[];
  top1Probability: number;
  top1Margin: number;
  policy: { version: string; minTop1Probability: number; minTop1Margin: number };
}

export interface BreedModelResult {
  status: PredictionStatus;
  reason: string | null;
  photoId: string | null;
  predictions: BreedCandidate[] | null;
  assessment: BreedAssessment | null;
  datasetVersion: string | null;
  sourceInfo: SourceInfo;
}

export interface AdoptionPrediction {
  status: PredictionStatus;
  reason: string | null;
  pAdoptNext30: number | null;
  horizonDays: 30 | null;
  daysInShelter: number | null; // the d these values were computed for
  sourceInfo: SourceInfo;
}

export interface RemainingStayPrediction {
  status: PredictionStatus;
  reason: string | null;
  statistic: "median";
  endpoint: "any_exit";
  estimatedDays: number | null;
  exceedsPredictionWindow: boolean | null;
  lowerBoundDays: number | null;
  daysInShelter: number | null;
  sourceInfo: SourceInfo;
}

export interface Predictions {
  computedForDate: IsoDate;
  daysInShelter: number;
  adoption30d: AdoptionPrediction;
  remainingStay: RemainingStayPrediction;
  photoScore: PhotoScore;
  breed: BreedModelResult;
}

// ---------- intake (contract §4) ----------

export interface IntakeCreated {
  intakeId: string;
  createdAt: IsoDateTime;
  status: "draft" | "published";
}

export interface UploadedPhoto {
  photoId: string;
  fileName: string;
  url: string;
  contentType: "image/jpeg" | "image/png";
  uploadedAt: IsoDateTime;
  photoScore?: PhotoScore; // kept by the BFF once the photo was rated (reopened drafts)
}

export interface RatePhotosResponse {
  ratings: Record<string, PhotoScore>;
  suggestedCoverId: string | null;
  suggestedCoverSource: SourceInfo;
}

export interface RuleValue {
  value: string | null;
  sourceInfo: SourceInfo;
}

export interface BreedSuggestion {
  value: string;
  prefill: boolean; // true only when assessment.status === "candidate"
  sourceInfo: SourceInfo;
}

export interface EstimateResponse {
  breedModel: BreedModelResult;
  speciesFromBreed: RuleValue;
  austinBreedSuggestion: BreedSuggestion | null;
}

export interface PredictionInput {
  species: Species;
  intakeType: string | null;
  intakeCondition: string | null;
  sexAtIntake: SexAtIntake | null;
  breedAtIntake: string | null;
  colorAtIntake: string | null;
  ageDaysApprox: number | null;
}

export interface Profile {
  spayedNeutered?: boolean | null;
  vaccination?: Vaccination;
  goodWithKids?: YesNoUnknown;
  goodWithDogs?: YesNoUnknown;
  goodWithCats?: YesNoUnknown;
  specialNeeds?: string;
  behaviorNotes?: string;
}

export interface PublishProfile extends Profile {
  name: string;
}

export type EditField = "coverPhoto" | "species" | "breed" | "isMixed";

export interface FieldEdit {
  field: EditField;
  model: "photo_score" | "breed_identification";
  aiValue: string | null;
  finalValue: string | null;
}

export interface IntakeSubmission {
  draftVersion?: number;
  intakeId: string;
  submittedAt: IsoDateTime;
  ai: {
    suggestedCoverId: string | null;
    breedModelPhotoId: string | null;
    speciesFromBreed: Species | null;
    austinBreedSuggestion: string | null;
    austinBreedPrefilled: boolean;
    isUncertain: boolean | null;
  };
  final: {
    coverPhotoId: string | null;
    intakeDate: IsoDate;
    predictionInput: PredictionInput;
    isMixed: boolean;
    ageGroup: AgeGroup | null; // staff-chosen; null = derive from ageDaysApprox
    profile: PublishProfile;
    description: string;
    descriptionSource: "template" | "staff" | "llm";
    descriptionProof?: string;
  };
  edits: FieldEdit[];
}

// ---------- animals / dashboard (contract §5) ----------

export type SuggestionStatus = "open" | "done" | "dismissed";

export interface Suggestion {
  id: string;
  message: string;
  actionLabel: string | null;
  status: SuggestionStatus;
  resolvedBy: "staff" | "system" | null;
  sourceInfo: SourceInfo;
  createdAt: IsoDateTime;
}

export interface ActionLog {
  id: string;
  description: string;
  staff: string;
  date: IsoDate;
}

export interface SuggestionChangeResponse {
  suggestion: Suggestion;
  actionLog: ActionLog | null;
}

export interface AnimalPhoto {
  photoId: string;
  url: string;
  uploadedAt: IsoDateTime;
  photoScore: PhotoScore;
}

export type ExitReason = "adopted" | "transferred" | "returned_to_owner" | "died" | "euthanized" | "other";
export type HoldReason = "medical" | "behavior" | "stray_hold" | "foster" | "other";
// Still in care but temporarily not open for adoption
export interface Hold {
  reason: HoldReason;
  note: string | null;
  since: IsoDate;
  setBy: string;
}

export interface Animal {
  revision?: number;
  updatedBy?: string;
  id: string;
  episodeId: string;
  name: string;
  status: "in_care" | "exited";
  intakeDate: IsoDate;
  exitDate: IsoDate | null;
  exitReason: ExitReason | null;
  hold: Hold | null;
  daysInShelter: number;
  intakeMonth: number;
  predictionInput: PredictionInput;
  species: Species;
  breed: string | null;
  isMixed: boolean;
  ageGroup: AgeGroup | null;
  ageGroupSource: "rule" | "staff" | null; // staff-chosen group, or derived from ageDaysApprox
  profile: Profile;
  description: { text: string; sourceInfo: SourceInfo };
  photos: AnimalPhoto[];
  coverPhotoId: string | null;
  photoUrl: string | null;
  predictions: Predictions;
  suggestions: Suggestion[];
  actionHistory: ActionLog[];
  createdAt: IsoDateTime;
  updatedAt: IsoDateTime;
}

export interface AnimalSummary {
  id: string;
  name: string;
  species: Species;
  breed: string | null;
  ageGroup: AgeGroup | null;
  daysInShelter: number;
  photoUrl: string | null;
  status: "in_care" | "exited";
  exitDate: IsoDate | null;
  exitReason: ExitReason | null;
  hold: Hold | null;
  predictions: Pick<Predictions, "adoption30d" | "remainingStay" | "photoScore">;
}

export type AnimalSortKey = "name" | "daysInShelter" | "pAdoptNext30" | "remainingStay" | "photoScore";

export interface ListAnimalsParams {
  status?: "in_care" | "exited" | "all";
  search?: string;
  species?: Species[];
  ageGroup?: AgeGroup[];
  predictionStatus?: PredictionStatus[]; // status of the Austin predictions (adoption30d)
  hasPhoto?: boolean;
  sort?: AnimalSortKey;
  order?: "asc" | "desc";
  page?: number;
  pageSize?: number;
}

export interface AnimalList {
  items: AnimalSummary[];
  total: number;
  page: number;
  pageSize: number;
  pageCount: number;
  openSuggestionCount: number;
  asOfDate: IsoDate;
}

export type ModelKey = "adoption30d" | "remainingStay" | "photoScore" | "breed";

export interface DashboardSummary {
  date: IsoDate;
  availableForAdoption: number; // in care and not on hold
  onHold: number;
  suggestionsActedThisWeek: number;
  models: { key: ModelKey; model: string; modelVersion: string }[];
  latestPredictionAt: IsoDateTime | null;
}

export interface AnimalUpdate {
  name?: string;
  coverPhotoId?: string;
  status?: "exited" | "in_care"; // "exited" is sent with exitReason; "in_care" reverts a past animal's exit
  exitDate?: IsoDate;
  exitReason?: ExitReason;
  hold?: { reason: HoldReason; note?: string | null } | null; // null releases the hold
  intakeDate?: IsoDate;
  predictionInput?: Partial<PredictionInput>;
  isMixed?: boolean;
  ageGroup?: AgeGroup | null; // staff-chosen; null = derive from ageDaysApprox
  profile?: Profile;
  description?: { text: string; source?: "template" | "staff" | "llm"; descriptionProof?: string };
}

export interface AnimalPhotoUploadResponse {
  revision?: number;
  photoId: string;
  photoUrl: string;
  photoScore: PhotoScore;
}

export interface AnimalPhotoDeleteResponse {
  revision?: number;
  coverPhotoId: string | null;
}

// ---------- health / monitoring (contract §7) ----------

export interface BffHealth {
  status: "ok";
  time: IsoDateTime;
  version: string;
}

export interface ServiceHealth {
  checkedAt: IsoDateTime;
  services: {
    key: "austin" | "moduleApi" | "bff";
    name: string;
    status: "up" | "down" | "unknown";
    httpStatus: number | null;
    latencyMs: number | null;
    healthMeaning: "models_loaded" | "process_alive";
    latencyIncludesColdStart: boolean; // the measured latency includes starting a new instance
    detail: string | null;
  }[];
}

export type StatusCounts = Record<PredictionStatus, number>;

export interface Histogram {
  binEdges: number[];
  counts: number[];
}

export interface PredictionDistribution {
  asOf: IsoDate;
  inCare: number;
  statusCounts: { adoption30d: StatusCounts; remainingStay: StatusCounts; photoScore: StatusCounts };
  histograms: {
    pAdoptNext30: Histogram;
    remainingStayDays: Histogram & { lowerBoundOnly: number };
    photoScore: Histogram;
  };
}

export interface EditRate {
  edited: number;
  total: number;
  rate: number | null;
}

export interface StaffFeedback {
  window: "all_time" | "recent";
  publishedIntakes: number;
  edits: { breed: EditRate; species: EditRate; isMixed: EditRate; coverPhoto: EditRate };
  suggestions: {
    rule: { done: number; dismissed: number; open: number };
    staff: { done: number; dismissed: number; open: number };
  };
}

// ---------- models / shelter (contract §8) ----------

export interface ModelInfo {
  key: ModelKey;
  model: string;
  question: string;
  wandbRun: string | null;
  wandbUrl: string | null;
  image: string | null;
  trainingData: string;
  population: Population;
  validation: { split: string; metrics: Record<string, number> };
  limitations: string[];
  source: string;
}

export interface ModelCatalog {
  disclaimer: string;
  models: ModelInfo[];
}

export interface Shelter {
  name: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  openingHours: string | null;
  website: string | null;
  description: string | null;
  updatedAt: IsoDateTime | null;
}

export type ShelterUpdate = Omit<Shelter, "updatedAt" | "name"> & { name: string };

// ---------- login (draft, contract §3.3) ----------

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  token: string;
  expiresAt: IsoDateTime;
  staff: { name: string; role: string; uid?: string; organizationName?: string | null; workspaceId?: string };
}
