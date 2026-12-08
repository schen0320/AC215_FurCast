// src/mocks/db.ts
// In-memory mock of the FurCast BFF (contract v0.3). It applies the contract's rules —
// prediction statuses, the > 60-day window, rule suggestions (Appendix C), 409s, feedback
// events — but never runs a model: values come only from src/mocks/fixtures.ts.
// State lives in memory and resets on page reload.

import type {
  ActionLog,
  AdoptionPrediction,
  Animal,
  AnimalList,
  AnimalSummary,
  BreedAssessment,
  BreedModelResult,
  DashboardSummary,
  EditField,
  EstimateResponse,
  Hold,
  IntakeSubmission,
  ListAnimalsParams,
  PhotoScore,
  PredictionDistribution,
  PredictionStatus,
  RatePhotosResponse,
  RemainingStayPrediction,
  LoginResponse,
  Shelter,
  StaffFeedback,
  Suggestion,
  SuggestionStatus,
  UploadedPhoto,
} from "@/types/api";
import {
  AUSTIN_BREED_RULE_ID,
  COVER_RULE_ID,
  DESCRIPTION_TEMPLATE_ID,
  MONITORING,
  OXFORD_SPECIES_RULE_ID,
  SUGGESTION_RULES,
  type SuggestionRuleId,
} from "@/config/rules";
import {
  ageGroupFromDays,
  austinBreedFor,
  highestScoringPhoto,
  missingModelInputs,
  speciesFromOxfordClass,
} from "@/lib/rules";
import { addDays, daysBetween, mondayOf, monthOf, todayInChicago } from "@/lib/chicagoDate";
import { BREED_FIXTURES } from "@/mocks/fixtures/breed";
import {
  FIXTURE_PHOTO_SCORES,
  PAWPULARITY_MEANING,
  REAL_AUSTIN_RESULTS,
  REAL_PAWPULARITY,
  SAMPLE_RECORD,
  SEED_ANIMALS,
  SEED_SHELTER,
  type AustinResult,
} from "@/mocks/fixtures/animals";

export const STAFF_NAME = "Shelter staff"; // BFF_DEFAULT_STAFF (no auth in MS4)

export class MockHttpError extends Error {
  status: number;
  code: string;
  fields?: string[];
  extra?: Record<string, unknown>;
  constructor(status: number, code: string, message: string, fields?: string[], extra?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.extra = extra;
  }
}

// ---------- model metadata used in SourceInfo ----------
const LGBM = { model: "lgbm", modelVersion: "dgc7360k", population: "austin_animal_center" } as const;
const COX = { model: "cox_cs", modelVersion: "jdimt3hz", population: "austin_animal_center" } as const;
const PAW = { model: "pawpularity_baseline_v1", modelVersion: "baseline_v1", population: "petfinder_my" } as const;
const BREED = { model: "efficientnet_b3", modelVersion: "oxford_b3_v1", population: "oxford_iiit_pet" } as const;
const BREED_POLICY = { version: "breed-uncertainty-v1", minTop1Probability: 0.65, minTop1Margin: 0.2 };

// ---------- builders ----------
function adoption(status: PredictionStatus, reason: string | null, d: number | null, r: AustinResult | null, at: string | null): AdoptionPrediction {
  return {
    status, reason,
    pAdoptNext30: r ? r.p : null,
    horizonDays: r ? 30 : null,
    daysInShelter: r ? d : null,
    sourceInfo: { source: "model", ...LGBM, computedAt: at },
  };
}
function remaining(status: PredictionStatus, reason: string | null, d: number | null, r: AustinResult | null, at: string | null): RemainingStayPrediction {
  return {
    status, reason, statistic: "median", endpoint: "any_exit",
    estimatedDays: r ? r.estimatedDays : null,
    exceedsPredictionWindow: r ? r.lowerBoundDays !== null : null,
    lowerBoundDays: r ? r.lowerBoundDays : null,
    daysInShelter: r ? d : null,
    sourceInfo: { source: "model", ...COX, computedAt: at },
  };
}
function photoScore(photoId: string | null, score: number | null, status: PredictionStatus, reason: string | null, at: string | null): PhotoScore {
  return {
    status, reason, photoId,
    displayScore: score, rawScore: score,
    meaning: score === null ? null : PAWPULARITY_MEANING,
    sourceInfo: { source: "model", ...PAW, computedAt: at },
  };
}
// Mirror of assess_uncertainty() in src/model-deploy/breed_identification/predict.py (module API side)
function assess(preds: { probability: number }[]): BreedAssessment {
  const top1 = preds[0].probability;
  const margin = top1 - (preds[1]?.probability ?? 0);
  const reasonCodes: BreedAssessment["reasonCodes"] = [];
  if (top1 < BREED_POLICY.minTop1Probability) reasonCodes.push("low_top1_confidence");
  if (margin < BREED_POLICY.minTop1Margin) reasonCodes.push("small_top2_margin");
  const uncertain = reasonCodes.length > 0;
  return {
    status: uncertain ? "uncertain" : "candidate", isUncertain: uncertain, requiresHumanReview: uncertain,
    displayLabel: uncertain ? "Possibly mixed breed / uncertain" : null,
    reasonCodes, top1Probability: top1, top1Margin: margin, policy: BREED_POLICY,
  };
}
function breedResult(photoId: string | null, fixtureIndex: number | null, at: string | null): BreedModelResult {
  if (fixtureIndex === null || photoId === null) {
    return { status: "no_photo", reason: null, photoId: null, predictions: null, assessment: null, datasetVersion: null,
      sourceInfo: { source: "model", ...BREED, computedAt: null } };
  }
  const f = BREED_FIXTURES[fixtureIndex % BREED_FIXTURES.length];
  return {
    status: "ok", reason: null, photoId, predictions: f.predictions, assessment: assess(f.predictions),
    datasetVersion: "oxford_clean_split_v1", sourceInfo: { source: "model", ...BREED, computedAt: at },
  };
}

// ---------- state ----------
interface FeedbackEvent {
  eventType: "suggestion_status" | "intake_edit" | "breed_confirmed" | "intake_published";
  animalId: string;
  suggestionId?: string;
  status?: SuggestionStatus;
  field?: EditField;
  suggestionSource?: string;
  timestamp: string;
}
interface Intake {
  id: string;
  status: "draft" | "published";
  photos: (UploadedPhoto & { score: PhotoScore | null })[];
  breed: BreedModelResult | null;
}
interface State {
  animals: Map<string, Animal & { breedConfirmed: boolean }>;
  intakes: Map<string, Intake>;
  events: FeedbackEvent[];
  shelter: Shelter;
  seq: number;
  photoSeq: number;
  // "animalId:suggestionId" → id of the "Completed" actionHistory entry, so unchecking can remove it
  completionLogs: Map<string, string>;
  // "animalId:ruleId" for rule suggestions staff marked done/dismissed: not re-suggested until the condition clears
  ruleSnoozed: Set<string>;
}

const nowIso = () => new Date().toISOString();
let state: State | null = null;

function isSampleRecord(input: Animal["predictionInput"]): boolean {
  return (Object.keys(SAMPLE_RECORD) as (keyof typeof SAMPLE_RECORD)[]).every((k) => input[k] === SAMPLE_RECORD[k]);
}

function seed(): State {
  const today = todayInChicago();
  const now = nowIso();
  const yesterday = new Date(Date.now() - 86_400_000).toISOString();
  const s: State = { animals: new Map(), intakes: new Map(), events: [], shelter: { ...SEED_SHELTER, updatedAt: null }, seq: 5000, photoSeq: 0, completionLogs: new Map(), ruleSnoozed: new Set() };
  for (const a of SEED_ANIMALS) {
    const intakeDate = addDays(today, -a.d);
    const photos = a.photos.map((p, i) => {
      const id = `ph_${a.id}_${i + 1}`;
      const score = p.score === "real" ? REAL_PAWPULARITY : p.score;
      return {
        photoId: id, url: p.url, uploadedAt: now,
        photoScore: score === null ? photoScore(id, null, "model_error", p.scoreReason ?? "timeout", null) : photoScore(id, score, "ok", null, now),
      };
    });
    const coverId = photos[0]?.photoId ?? null;
    let ad: AdoptionPrediction;
    let rs: RemainingStayPrediction;
    if (a.austin.kind === "real") {
      ad = adoption("ok", null, a.austin.d, REAL_AUSTIN_RESULTS[a.austin.d], now);
      rs = remaining("ok", null, a.austin.d, REAL_AUSTIN_RESULTS[a.austin.d], now);
    } else if (a.austin.kind === "retained_error") {
      ad = adoption("model_error", a.austin.reason, a.austin.d, REAL_AUSTIN_RESULTS[a.austin.d], yesterday);
      rs = remaining("model_error", a.austin.reason, a.austin.d, REAL_AUSTIN_RESULTS[a.austin.d], yesterday);
    } else {
      ad = adoption("model_error", a.austin.reason, null, null, null);
      rs = remaining("model_error", a.austin.reason, null, null, null);
    }
    const animal: Animal & { breedConfirmed: boolean } = {
      id: a.id, episodeId: `ep_${a.id}`, name: a.name, status: "in_care", intakeDate, exitDate: null, exitReason: null, hold: null,
      daysInShelter: a.d, intakeMonth: monthOf(intakeDate), predictionInput: { ...a.intake },
      species: a.intake.species, breed: a.intake.breedAtIntake, isMixed: a.isMixed, ageGroup: null, ageGroupSource: null,
      profile: a.profile, description: { text: a.description, sourceInfo: { source: "staff" } },
      photos, coverPhotoId: coverId, photoUrl: photos[0]?.url ?? null,
      predictions: {
        computedForDate: today, daysInShelter: a.d, adoption30d: ad, remainingStay: rs,
        photoScore: photos[0]?.photoScore ?? photoScore(null, null, "no_photo", null, null),
        breed: breedResult(coverId, a.breedFixture, now),
      },
      suggestions: [], actionHistory: [], createdAt: now, updatedAt: now, breedConfirmed: !!a.breedConfirmed,
    };
    if (a.staffSuggestion) {
      animal.suggestions.push({
        id: `s-${a.id}-staff`, message: a.staffSuggestion, actionLabel: null, status: "open", resolvedBy: null,
        sourceInfo: { source: "staff", updatedAt: now }, createdAt: now,
      });
    }
    animal.actionHistory.push({ id: `a-${a.id}-1`, description: "Profile published", staff: STAFF_NAME, date: intakeDate });
    s.animals.set(a.id, animal);
    refresh(animal);
  }
  return s;
}

export function db(): State {
  if (!state) state = seed();
  return state;
}
export function resetDb() {
  state = null;
}

// ---------- derived fields + rules (contract §5.2, §6.2, Appendix C/D) ----------
function refresh(a: Animal & { breedConfirmed: boolean }) {
  const today = todayInChicago();
  a.daysInShelter = daysBetween(a.intakeDate, a.exitDate ?? today);
  a.intakeMonth = monthOf(a.intakeDate);
  a.species = a.predictionInput.species;
  a.breed = a.predictionInput.breedAtIntake;
  const age = a.predictionInput.ageDaysApprox;
  // A staff-chosen group wins; otherwise derive it from the age today (rule age_group_v1)
  if (a.ageGroupSource !== "staff") {
    a.ageGroup = ageGroupFromDays(age === null ? null : age + a.daysInShelter, a.species);
    a.ageGroupSource = a.ageGroup ? "rule" : null;
  }
  const p = a.predictions;
  p.computedForDate = today;
  p.daysInShelter = a.daysInShelter;
  if (a.status === "exited") {
    for (const sub of [p.adoption30d, p.remainingStay]) {
      sub.status = "not_available";
      sub.reason = "animal_exited";
    }
  } else if (a.daysInShelter > 60) {
    p.adoption30d = adoption("outside_model_window", "days_in_shelter_gt_60", null, null, null);
    p.remainingStay = remaining("outside_model_window", "days_in_shelter_gt_60", null, null, null);
  }
  const cover = a.photos.find((ph) => ph.photoId === a.coverPhotoId) ?? null;
  a.photoUrl = cover?.url ?? null;
  p.photoScore = cover ? cover.photoScore : photoScore(null, null, "no_photo", null, null);
  if (a.photos.length === 0) p.breed = breedResult(null, null, null);
  evaluateRules(a);
}

function ruleCondition(a: Animal & { breedConfirmed: boolean }, id: SuggestionRuleId): string[] | boolean {
  switch (id) {
    case "no_photo_v1":
      return a.photos.length === 0;
    case "cover_not_highest_v1": {
      const scored = a.photos.filter((ph) => ph.photoScore.status === "ok");
      if (scored.length < 2) return false;
      const best = highestScoringPhoto(scored.map((ph) => ({ id: ph.photoId, score: ph.photoScore.displayScore })));
      return best !== a.coverPhotoId;
    }
    case "no_description_v1":
      return a.description.text.trim() === "";
    case "confirm_breed_v1":
      return !!a.predictions.breed.assessment?.requiresHumanReview && !a.breedConfirmed;
    case "missing_model_inputs_v1": {
      const missing = missingModelInputs(a.predictionInput as unknown as Record<string, unknown>);
      return missing.length ? missing : false;
    }
  }
}

function evaluateRules(a: Animal & { breedConfirmed: boolean }) {
  // Closed record, or not open for adoption: no new promotion suggestions
  if (a.status === "exited" || a.hold) return;
  for (const id of Object.keys(SUGGESTION_RULES) as SuggestionRuleId[]) {
    const cond = ruleCondition(a, id);
    const holds = Array.isArray(cond) ? cond.length > 0 : cond;
    const open = a.suggestions.find((s) => s.sourceInfo.ruleId === id && s.status === "open");
    const snoozeKey = `${a.id}:${id}`;
    // `state` is still null while seed() evaluates the fixtures; nothing is snoozed then
    if (!holds) state?.ruleSnoozed.delete(snoozeKey);
    if (holds && !open && !state?.ruleSnoozed.has(snoozeKey)) {
      const def = SUGGESTION_RULES[id];
      const message = def.message.replace("{name}", a.name).replace("{fields}", Array.isArray(cond) ? cond.join(", ") : "");
      a.suggestions.push({
        id: `s-${a.id}-${id}-${a.suggestions.length + 1}`, message, actionLabel: def.actionLabel, status: "open", resolvedBy: null,
        sourceInfo: { source: "rule", ruleId: id }, createdAt: nowIso(),
      });
    } else if (!holds && open) {
      open.status = "done";
      open.resolvedBy = "system";
    }
  }
}

const log = (a: Animal, description: string): ActionLog => {
  const entry = { id: `a-${a.id}-${a.actionHistory.length + 1}-${Date.now()}`, description, staff: STAFF_NAME, date: todayInChicago() };
  a.actionHistory = [...a.actionHistory, entry].slice(-20);
  return entry;
};

function getAnimalRecord(id: string) {
  const a = db().animals.get(id);
  if (!a) throw new MockHttpError(404, "ANIMAL_NOT_FOUND", `Animal ${id} not found`);
  return a;
}

function publicAnimal(a: Animal & { breedConfirmed: boolean }): Animal {
  const copy = structuredClone(a) as Animal & { breedConfirmed?: boolean };
  delete copy.breedConfirmed;
  return copy;
}

// ---------- dashboard ----------
export function getSummary(): DashboardSummary {
  const s = db();
  const all = [...s.animals.values()];
  all.forEach(refresh);
  const monday = mondayOf(todayInChicago());
  // Count suggestions whose latest status change this week is done / dismissed (a check that was
  // later unchecked does not count)
  const latest = new Map<string, FeedbackEvent>();
  for (const e of s.events) if (e.eventType === "suggestion_status") latest.set(`${e.animalId}:${e.suggestionId}`, e);
  const acted = [...latest.values()].filter((e) => e.status !== "open" && e.timestamp.slice(0, 10) >= monday).length;
  const times = all.map((a) => a.predictions.adoption30d.sourceInfo.computedAt).filter((t): t is string => !!t).sort();
  return {
    date: todayInChicago(),
    availableForAdoption: all.filter((a) => a.status === "in_care" && !a.hold).length,
    onHold: all.filter((a) => a.status === "in_care" && a.hold).length,
    suggestionsActedThisWeek: acted,
    models: [
      { key: "adoption30d", model: "lgbm", modelVersion: "dgc7360k" },
      { key: "remainingStay", model: "cox_cs", modelVersion: "jdimt3hz" },
      { key: "photoScore", model: "pawpularity_baseline_v1", modelVersion: "baseline_v1" },
      { key: "breed", model: "efficientnet_b3", modelVersion: "oxford_b3_v1" },
    ],
    latestPredictionAt: times.at(-1) ?? null,
  };
}

const SORTS = ["name", "daysInShelter", "pAdoptNext30", "remainingStay", "photoScore"];

export function listAnimals(params: ListAnimalsParams): AnimalList {
  if (params.sort && !SORTS.includes(params.sort)) throw new MockHttpError(400, "INVALID_PARAMETER", `sort must be one of ${SORTS.join(", ")}`);
  const pageSize = params.pageSize ?? 6;
  if (pageSize < 1 || pageSize > 100) throw new MockHttpError(400, "INVALID_PARAMETER", "pageSize must be 1–100");
  const all = [...db().animals.values()];
  all.forEach(refresh);
  const status = params.status ?? "in_care";
  let rows = status === "all" ? all : all.filter((a) => a.status === status);
  if (params.species?.length) rows = rows.filter((a) => params.species!.includes(a.species));
  if (params.ageGroup?.length) rows = rows.filter((a) => a.ageGroup && params.ageGroup!.includes(a.ageGroup));
  if (params.predictionStatus?.length) rows = rows.filter((a) => params.predictionStatus!.includes(a.predictions.adoption30d.status));
  if (params.hasPhoto !== undefined) rows = rows.filter((a) => (a.photos.length > 0) === params.hasPhoto);
  const q = params.search?.trim().toLowerCase();
  if (q) rows = rows.filter((a) => a.name.toLowerCase().includes(q) || a.id.includes(q) || (a.breed ?? "").toLowerCase().includes(q));

  const key = params.sort ?? "daysInShelter";
  const sign = params.sort ? ((params.order ?? "asc") === "asc" ? 1 : -1) : -1;
  const value = (a: Animal): number | string | null => {
    const p = a.predictions;
    if (key === "name") return a.name.toLowerCase();
    if (key === "daysInShelter") return a.daysInShelter;
    if (key === "pAdoptNext30") return p.adoption30d.pAdoptNext30;
    if (key === "photoScore") return p.photoScore.displayScore;
    const r = p.remainingStay;
    return r.exceedsPredictionWindow && r.lowerBoundDays !== null ? r.lowerBoundDays + 0.5 : r.estimatedDays;
  };
  rows.sort((x, y) => {
    const a = value(x), b = value(y);
    if (a === null && b === null) return x.name.localeCompare(y.name);
    if (a === null) return 1;
    if (b === null) return -1;
    const diff = typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b));
    return diff === 0 ? x.name.localeCompare(y.name) : diff * sign;
  });

  const total = rows.length;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const page = Math.min(Math.max(1, params.page ?? 1), pageCount);
  const items: AnimalSummary[] = rows.slice((page - 1) * pageSize, page * pageSize).map((a) => ({
    id: a.id, name: a.name, species: a.species, breed: a.breed, ageGroup: a.ageGroup, daysInShelter: a.daysInShelter,
    photoUrl: a.photoUrl, status: a.status, exitDate: a.exitDate, exitReason: a.exitReason, hold: a.hold && { ...a.hold },
    predictions: structuredClone({ adoption30d: a.predictions.adoption30d, remainingStay: a.predictions.remainingStay, photoScore: a.predictions.photoScore }),
  }));
  const openSuggestionCount = rows.flatMap((a) => a.suggestions).filter((s) => s.status === "open").length;
  return { items, total, page, pageSize, pageCount, openSuggestionCount, asOfDate: todayInChicago() };
}

export function getAnimal(id: string): Animal {
  const a = getAnimalRecord(id);
  refresh(a);
  return publicAnimal(a);
}

// Austin "recompute" after model inputs change. The mock has no model: only the README §2.4
// sample record at d ∈ {0, 14, 30, 60} has real values; anything else is not_available.
function recomputeAustin(a: Animal & { breedConfirmed: boolean }) {
  const d = daysBetween(a.intakeDate, todayInChicago());
  const real = isSampleRecord(a.predictionInput) && d in REAL_AUSTIN_RESULTS ? REAL_AUSTIN_RESULTS[d as 0 | 14 | 30 | 60] : null;
  const now = nowIso();
  a.predictions.adoption30d = real ? adoption("ok", null, d, real, now) : adoption("not_available", "mock_no_model", null, null, null);
  a.predictions.remainingStay = real ? remaining("ok", null, d, real, now) : remaining("not_available", "mock_no_model", null, null, null);
}

const TEXT_INPUTS = ["intakeType", "intakeCondition", "breedAtIntake", "colorAtIntake"] as const;

const EXIT_REASONS = ["adopted", "transferred", "returned_to_owner", "died", "euthanized", "other"];
const HOLD_REASONS = ["medical", "behavior", "stray_hold", "foster", "other"];
const UPDATE_KEYS = ["name", "intakeDate", "coverPhotoId", "status", "exitDate", "exitReason", "hold", "predictionInput", "isMixed", "ageGroup", "profile", "description"];

function validateUpdate(body: Record<string, unknown>): string[] {
  const out: string[] = [];
  // openapi AnimalUpdate: minProperties 1, additionalProperties false
  if (Object.keys(body).length === 0) out.push("body");
  for (const k of Object.keys(body)) if (!UPDATE_KEYS.includes(k)) out.push(k);
  if ("name" in body && (typeof body.name !== "string" || !body.name.trim() || body.name.length > 100)) out.push("name");
  if ("intakeDate" in body && (typeof body.intakeDate !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(body.intakeDate) || body.intakeDate > todayInChicago())) {
    out.push("intakeDate");
  }
  // Same rules as the BFF: an exit needs status and reason together; the date only comes with them.
  // status "in_care" (revert a past animal's exit) comes without a reason or date.
  if ((body.status === "exited") !== EXIT_REASONS.includes(body.exitReason as string) || ("status" in body && body.status !== "exited" && body.status !== "in_care")) {
    out.push("exitReason");
  }
  if ("exitDate" in body && (body.status !== "exited" || typeof body.exitDate !== "string" || body.exitDate > todayInChicago())) out.push("exitDate");
  const hold = body.hold as { reason?: string } | null | undefined;
  if (hold !== undefined && hold !== null && !HOLD_REASONS.includes(hold.reason as string)) out.push("hold.reason");
  const pi = body.predictionInput as Record<string, unknown> | undefined;
  if (pi) {
    if ("species" in pi && !["Dog", "Cat"].includes(pi.species as string)) out.push("predictionInput.species");
    if ("sexAtIntake" in pi && pi.sexAtIntake !== null && !["Female", "Male", "Unknown"].includes(pi.sexAtIntake as string)) out.push("predictionInput.sexAtIntake");
    if ("ageDaysApprox" in pi && pi.ageDaysApprox !== null && !(typeof pi.ageDaysApprox === "number" && Number.isFinite(pi.ageDaysApprox) && pi.ageDaysApprox >= 0)) {
      out.push("predictionInput.ageDaysApprox");
    }
    for (const k of TEXT_INPUTS) {
      if (k in pi && pi[k] !== null && (typeof pi[k] !== "string" || (pi[k] as string).length > 100)) out.push(`predictionInput.${k}`);
    }
  }
  return out;
}

export function updateAnimal(id: string, body: Record<string, unknown>): Animal {
  const a = getAnimalRecord(id);
  const wasExited = a.status === "exited";
  // Same as the BFF: an exited animal only accepts an outcome change or a revert to in care
  if (wasExited && (!("status" in body) || Object.keys(body).some((k) => !["status", "exitReason", "exitDate"].includes(k)))) {
    throw new MockHttpError(409, "ANIMAL_ALREADY_EXITED", "This animal has already exited.");
  }
  const fields = validateUpdate(body);
  if (fields.length) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", fields);

  if (typeof body.name === "string" && body.name.trim() !== a.name) {
    a.name = body.name.trim();
    log(a, "Name updated");
  }
  let inputsChanged = false;
  if (typeof body.intakeDate === "string" && body.intakeDate !== a.intakeDate) {
    a.intakeDate = body.intakeDate;
    inputsChanged = true;
  }
  const pi = body.predictionInput as Partial<Animal["predictionInput"]> | undefined;
  if (pi && Object.keys(pi).length) {
    const next = { ...a.predictionInput, ...pi };
    if (next.breedAtIntake !== a.predictionInput.breedAtIntake) a.breedConfirmed = true; // staff set the breed
    a.predictionInput = next;
    inputsChanged = true;
  }
  if (inputsChanged) {
    recomputeAustin(a);
    log(a, "Intake details updated");
  }
  if ("ageGroup" in body) {
    const g = body.ageGroup as Animal["ageGroup"];
    if (g !== null && !["Puppy", "Kitten", "Young", "Adult", "Senior"].includes(g)) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["ageGroup"]);
    a.ageGroup = g;
    a.ageGroupSource = g ? "staff" : null; // null → derived again in refresh()
    log(a, "Age group updated");
  }
  if (typeof body.isMixed === "boolean" && body.isMixed !== a.isMixed) {
    a.isMixed = body.isMixed;
    log(a, "Mixed-breed flag updated");
  }
  if (body.profile && typeof body.profile === "object" && Object.keys(body.profile).length) {
    a.profile = { ...a.profile, ...(body.profile as Animal["profile"]) };
    log(a, "Profile details updated");
  }
  if (typeof body.coverPhotoId === "string") {
    if (!a.photos.some((p) => p.photoId === body.coverPhotoId)) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["coverPhotoId"]);
    a.coverPhotoId = body.coverPhotoId;
    log(a, "Cover photo changed");
  }
  if ("hold" in body) {
    const hold = body.hold as { reason: Hold["reason"]; note?: string | null } | null;
    a.hold = hold && { reason: hold.reason, note: hold.note?.trim() || null, since: todayInChicago(), setBy: "You" };
    log(a, hold ? "Put on hold" : "Hold released");
  }
  // Same as the BFF: an exit or a new hold closes the open suggestions once
  if (body.status === "exited" || body.hold) {
    for (const s of a.suggestions) if (s.status === "open") Object.assign(s, { status: "dismissed", resolvedBy: "system" });
  }
  if (body.status === "exited") {
    const exitDate = (body.exitDate as string) ?? todayInChicago();
    if (exitDate < a.intakeDate) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["exitDate"]);
    a.status = "exited";
    a.exitDate = exitDate;
    a.exitReason = body.exitReason as Animal["exitReason"];
    a.hold = null;
    log(a, wasExited ? "Outcome changed" : "Outcome recorded");
  }
  if (body.status === "in_care" && wasExited) {
    // Revert the exit: back in care; staff notes the exit closed are open again
    a.status = "in_care";
    a.exitDate = null;
    a.exitReason = null;
    for (const s of a.suggestions) {
      if (s.status === "dismissed" && s.resolvedBy === "system" && s.sourceInfo.source === "staff") Object.assign(s, { status: "open", resolvedBy: null });
    }
    recomputeAustin(a);
    log(a, "Outcome reverted");
  }
  const desc = body.description as { text?: string; source?: string } | undefined;
  if (desc?.text !== undefined) {
    a.description = { text: desc.text, sourceInfo: desc.source === "template" ? { source: "template", ruleId: DESCRIPTION_TEMPLATE_ID } : { source: "staff", updatedAt: nowIso() } };
    log(a, "Description updated");
  }
  a.updatedAt = nowIso();
  refresh(a);
  return publicAnimal(a);
}

export function uploadAnimalPhoto(id: string, file: File) {
  const a = getAnimalRecord(id);
  checkImage(file);
  const s = db();
  const photoId = `ph_${++s.photoSeq}_new`;
  const score = FIXTURE_PHOTO_SCORES[s.photoSeq % FIXTURE_PHOTO_SCORES.length];
  const ps = photoScore(photoId, score, "ok", null, nowIso());
  a.photos.push({ photoId, url: URL.createObjectURL(file), uploadedAt: nowIso(), photoScore: ps });
  if (!a.coverPhotoId) a.coverPhotoId = photoId;
  log(a, "Photo uploaded");
  refresh(a);
  return { photoId, photoUrl: a.photos.at(-1)!.url, photoScore: ps };
}

export function deleteAnimalPhoto(id: string, photoId: string) {
  const a = getAnimalRecord(id);
  const index = a.photos.findIndex((p) => p.photoId === photoId);
  if (index < 0) throw new MockHttpError(404, "PHOTO_NOT_FOUND", "Photo not found.");
  a.photos.splice(index, 1);
  if (a.coverPhotoId === photoId) {
    // Highest-scoring remaining photo, as the BFF does
    const scored = a.photos.filter((p) => p.photoScore.status === "ok" && p.photoScore.displayScore !== null);
    const best = scored.sort((x, y) => (y.photoScore.displayScore ?? 0) - (x.photoScore.displayScore ?? 0))[0];
    a.coverPhotoId = best?.photoId ?? a.photos[0]?.photoId ?? null;
  }
  log(a, "Photo removed");
  refresh(a);
  return { coverPhotoId: a.coverPhotoId };
}

export function addSuggestion(animalId: string, body: { message?: string; actionLabel?: string }) {
  const a = getAnimalRecord(animalId);
  const message = (body.message ?? "").trim();
  if (!message || message.length > 300) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["message"]);
  const suggestion: Suggestion = {
    id: `s-${a.id}-staff-${Date.now()}`, message, actionLabel: body.actionLabel ?? null, status: "open", resolvedBy: null,
    sourceInfo: { source: "staff", updatedAt: nowIso() }, createdAt: nowIso(),
  };
  a.suggestions.push(suggestion);
  const actionLog = log(a, `Suggestion added: "${message}"`);
  return { suggestion: structuredClone(suggestion), actionLog };
}

const ALLOWED: Record<SuggestionStatus, SuggestionStatus[]> = { open: ["done", "dismissed"], done: ["open"], dismissed: [] };

export function updateSuggestion(animalId: string, sid: string, body: { status?: SuggestionStatus; reason?: string; expectedStatus?: SuggestionStatus }) {
  const a = getAnimalRecord(animalId);
  const s = a.suggestions.find((x) => x.id === sid);
  if (!s) throw new MockHttpError(404, "SUGGESTION_NOT_FOUND", `Suggestion ${sid} not found`);
  if (!body.status || !["open", "done", "dismissed"].includes(body.status)) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["status"]);
  const conflict = (msg: string) => new MockHttpError(409, "SUGGESTION_CONFLICT", msg, undefined, { suggestion: structuredClone(s) });
  if (body.expectedStatus && body.expectedStatus !== s.status) throw conflict(`This suggestion is now "${s.status}".`);
  if (s.resolvedBy === "system") throw conflict("This suggestion was resolved automatically.");
  if (!ALLOWED[s.status].includes(body.status)) throw conflict(`Cannot change a "${s.status}" suggestion to "${body.status}".`);
  const wasDone = s.status === "done";
  s.status = body.status;
  s.resolvedBy = body.status === "open" ? null : "staff";
  const key = `${animalId}:${sid}`;
  let actionLog: ActionLog | null = null;
  if (body.status === "done") {
    actionLog = log(a, `Completed: ${s.actionLabel ?? s.message}`);
    db().completionLogs.set(key, actionLog.id);
  }
  if (body.status === "dismissed") actionLog = log(a, `Suggestion dismissed: "${body.reason ?? s.actionLabel ?? s.message}"`);
  const ruleId = s.sourceInfo.ruleId;
  if (ruleId) {
    const snoozeKey = `${animalId}:${ruleId}`;
    if (body.status === "open") db().ruleSnoozed.delete(snoozeKey);
    else db().ruleSnoozed.add(snoozeKey);
  }
  if (body.status === "done" && s.sourceInfo.ruleId === "confirm_breed_v1") {
    a.breedConfirmed = true;
    db().events.push({ eventType: "breed_confirmed", animalId, timestamp: nowIso() });
  }
  // Unchecking (done → open) reverts the check: remove its "Completed" entry and undo its effect
  if (wasDone && body.status === "open") {
    const logId = db().completionLogs.get(key);
    a.actionHistory = a.actionHistory.filter((x) => x.id !== logId);
    db().completionLogs.delete(key);
    if (s.sourceInfo.ruleId === "confirm_breed_v1") a.breedConfirmed = false;
  }
  db().events.push({ eventType: "suggestion_status", animalId, suggestionId: sid, status: body.status, suggestionSource: s.sourceInfo.source, timestamp: nowIso() });
  refresh(a);
  return { suggestion: structuredClone(s), actionLog };
}

// ---------- intake ----------
const MAX_BYTES = 8 * 1024 * 1024;
function checkImage(file: File) {
  if (file.type !== "image/jpeg" && file.type !== "image/png") throw new MockHttpError(415, "UNSUPPORTED_MEDIA_TYPE", "Upload a JPEG or PNG image.");
  if (file.size > MAX_BYTES) throw new MockHttpError(413, "PAYLOAD_TOO_LARGE", "Image exceeds 8 MB.");
}

function getIntake(id: string, mustBeDraft = true) {
  const intake = db().intakes.get(id);
  if (!intake) throw new MockHttpError(404, "INTAKE_NOT_FOUND", `Intake ${id} not found`);
  if (mustBeDraft && intake.status === "published") throw new MockHttpError(409, "INTAKE_ALREADY_PUBLISHED", "This intake has already been published.");
  return intake;
}

export function createIntake() {
  const s = db();
  const id = `in_${++s.seq}`;
  s.intakes.set(id, { id, status: "draft", photos: [], breed: null });
  return { intakeId: id, createdAt: nowIso(), status: "draft" as const };
}

export function addIntakePhotos(id: string, files: File[]) {
  const intake = getIntake(id);
  if (files.length === 0) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["files"]);
  files.forEach(checkImage); // validate all before storing any
  const s = db();
  const added = files.map((f) => {
    const p = {
      photoId: `ph_${++s.photoSeq}`, fileName: f.name, url: URL.createObjectURL(f),
      contentType: f.type as UploadedPhoto["contentType"], uploadedAt: nowIso(), score: null,
    };
    intake.photos.push(p);
    return p;
  });
  return {
    photos: added.map((p) => ({ photoId: p.photoId, fileName: p.fileName, url: p.url, contentType: p.contentType, uploadedAt: p.uploadedAt })),
  };
}

export function deleteIntakePhoto(id: string, photoId: string) {
  const intake = getIntake(id);
  if (!intake.photos.some((p) => p.photoId === photoId)) throw new MockHttpError(404, "PHOTO_NOT_FOUND", `Photo ${photoId} not found`);
  intake.photos = intake.photos.filter((p) => p.photoId !== photoId);
}

export function ratePhotos(id: string, photoIds?: string[]): RatePhotosResponse {
  const intake = getIntake(id);
  const targets = photoIds ? intake.photos.filter((p) => photoIds.includes(p.photoId)) : intake.photos.filter((p) => !p.score);
  if (photoIds && targets.length !== photoIds.length) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["photoIds"]);
  for (const p of targets) {
    // The first photo ever rated gets the one real Pawpularity output; later ones get FIXTURE values.
    const n = intake.photos.indexOf(p);
    const score = n === 0 ? REAL_PAWPULARITY : FIXTURE_PHOTO_SCORES[n % FIXTURE_PHOTO_SCORES.length];
    p.score = photoScore(p.photoId, score, "ok", null, nowIso());
  }
  const ratings: Record<string, PhotoScore> = {};
  for (const p of intake.photos) if (p.score) ratings[p.photoId] = p.score;
  const suggestedCoverId = highestScoringPhoto(intake.photos.map((p) => ({ id: p.photoId, score: p.score?.status === "ok" ? p.score.displayScore : null })));
  return { ratings, suggestedCoverId, suggestedCoverSource: { source: "rule", ruleId: COVER_RULE_ID, basedOn: "ratings.*.displayScore" } };
}

export function estimate(id: string, coverPhotoId: string | undefined): EstimateResponse {
  const intake = getIntake(id);
  if (!coverPhotoId || !intake.photos.some((p) => p.photoId === coverPhotoId)) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", ["coverPhotoId"]);
  const n = Number(id.replace(/\D/g, "")) || 0; // rotate through the real breed fixtures per intake
  const breed = breedResult(coverPhotoId, n, nowIso());
  intake.breed = breed;
  const top = breed.predictions?.[0]?.breed ?? null;
  const mapped = austinBreedFor(top, breed.assessment);
  return {
    breedModel: breed,
    speciesFromBreed: { value: speciesFromOxfordClass(top), sourceInfo: { source: "rule", ruleId: OXFORD_SPECIES_RULE_ID, basedOn: "breedModel.predictions[0].breed" } },
    austinBreedSuggestion: mapped ? { ...mapped, sourceInfo: { source: "rule", ruleId: AUSTIN_BREED_RULE_ID, basedOn: "breedModel.predictions[0].breed" } } : null,
  };
}

function validateSubmission(sub: IntakeSubmission): string[] {
  const out: string[] = [];
  const f = sub.final;
  if (!f?.profile?.name?.trim() || f.profile.name.length > 100) out.push("final.profile.name");
  const today = todayInChicago();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(f?.intakeDate ?? "") || f.intakeDate > today) out.push("final.intakeDate");
  const pi = f?.predictionInput;
  if (!pi || !["Dog", "Cat"].includes(pi.species)) out.push("final.predictionInput.species");
  if (pi && pi.sexAtIntake !== null && !["Female", "Male", "Unknown"].includes(pi.sexAtIntake)) out.push("final.predictionInput.sexAtIntake");
  if (pi && pi.ageDaysApprox !== null && !(Number.isFinite(pi.ageDaysApprox) && pi.ageDaysApprox >= 0)) out.push("final.predictionInput.ageDaysApprox");
  for (const k of ["intakeType", "intakeCondition", "breedAtIntake", "colorAtIntake"] as const) {
    const v = pi?.[k];
    if (v !== null && v !== undefined && (typeof v !== "string" || v.length > 100)) out.push(`final.predictionInput.${k}`);
  }
  return out;
}

export function publish(id: string, sub: IntakeSubmission): Animal {
  const intake = getIntake(id);
  const fields = validateSubmission(sub);
  if (fields.length) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", fields);
  const s = db();
  const now = nowIso();
  const f = sub.final;
  const today = todayInChicago();
  const d = daysBetween(f.intakeDate, today);
  // Austin: the mock has no model. Only the README §2.4 sample record at d ∈ {0,14,30,60} has real values.
  const real = isSampleRecord(f.predictionInput) && d in REAL_AUSTIN_RESULTS ? REAL_AUSTIN_RESULTS[d as 0 | 14 | 30 | 60] : null;
  const animalId = String(++s.seq);
  const photos = intake.photos.map((p) => ({
    photoId: p.photoId, url: p.url, uploadedAt: p.uploadedAt,
    photoScore: p.score ?? photoScore(p.photoId, null, "not_available", "not_rated", null),
  }));
  const animal: Animal & { breedConfirmed: boolean } = {
    id: animalId, episodeId: `ep_${animalId}`, name: f.profile.name.trim(), status: "in_care", intakeDate: f.intakeDate, exitDate: null, exitReason: null, hold: null,
    daysInShelter: d, intakeMonth: monthOf(f.intakeDate), predictionInput: { ...f.predictionInput },
    species: f.predictionInput.species, breed: f.predictionInput.breedAtIntake, isMixed: f.isMixed,
    ageGroup: f.ageGroup ?? null, ageGroupSource: f.ageGroup ? "staff" : null,
    profile: {
      spayedNeutered: f.profile.spayedNeutered, vaccination: f.profile.vaccination, goodWithKids: f.profile.goodWithKids,
      goodWithDogs: f.profile.goodWithDogs, goodWithCats: f.profile.goodWithCats, specialNeeds: f.profile.specialNeeds,
      behaviorNotes: f.profile.behaviorNotes,
    },
    description: { text: f.description, sourceInfo: f.descriptionSource === "template" ? { source: "template", ruleId: DESCRIPTION_TEMPLATE_ID } : { source: "staff" } },
    photos, coverPhotoId: f.coverPhotoId ?? photos[0]?.photoId ?? null, photoUrl: null,
    predictions: {
      computedForDate: today, daysInShelter: d,
      adoption30d: real ? adoption("ok", null, d, real, now) : adoption("not_available", "mock_no_model", null, null, null),
      remainingStay: real ? remaining("ok", null, d, real, now) : remaining("not_available", "mock_no_model", null, null, null),
      photoScore: photoScore(null, null, "no_photo", null, null),
      breed: intake.breed ?? breedResult(null, null, null),
    },
    suggestions: [], actionHistory: [], createdAt: now, updatedAt: now,
    breedConfirmed: sub.edits.some((e) => e.field === "breed"),
  };
  log(animal, "Profile published");
  for (const e of sub.edits) s.events.push({ eventType: "intake_edit", animalId, field: e.field, timestamp: now });
  s.events.push({ eventType: "intake_published", animalId, timestamp: now });
  intake.status = "published";
  s.animals.set(animalId, animal);
  refresh(animal);
  return publicAnimal(animal);
}

// ---------- monitoring ----------
function zeroCounts(): Record<PredictionStatus, number> {
  return { ok: 0, not_available: 0, outside_model_window: 0, no_photo: 0, model_error: 0 };
}
function histogram(values: number[], edges: readonly number[]) {
  const counts = new Array(edges.length - 1).fill(0);
  for (const v of values) {
    for (let i = 0; i < edges.length - 1; i++) {
      const last = i === edges.length - 2;
      if (v >= edges[i] && (v < edges[i + 1] || (last && v <= edges[i + 1]))) {
        counts[i]++;
        break;
      }
    }
  }
  return { binEdges: [...edges], counts };
}

export function predictionDistribution(): PredictionDistribution {
  const inCare = [...db().animals.values()].filter((a) => a.status === "in_care");
  inCare.forEach(refresh);
  const sc = { adoption30d: zeroCounts(), remainingStay: zeroCounts(), photoScore: zeroCounts() };
  const p: number[] = [], rs: number[] = [], ps: number[] = [];
  let lowerBoundOnly = 0;
  for (const a of inCare) {
    const x = a.predictions;
    sc.adoption30d[x.adoption30d.status]++;
    sc.remainingStay[x.remainingStay.status]++;
    sc.photoScore[x.photoScore.status]++;
    // latest values only when status is ok (retained values after an error are not "current")
    if (x.adoption30d.status === "ok" && x.adoption30d.pAdoptNext30 !== null) p.push(x.adoption30d.pAdoptNext30);
    if (x.remainingStay.status === "ok") {
      if (x.remainingStay.exceedsPredictionWindow) lowerBoundOnly++;
      else if (x.remainingStay.estimatedDays !== null) rs.push(x.remainingStay.estimatedDays);
    }
    if (x.photoScore.status === "ok" && x.photoScore.displayScore !== null) ps.push(x.photoScore.displayScore);
  }
  return {
    asOf: todayInChicago(), inCare: inCare.length, statusCounts: sc,
    histograms: {
      pAdoptNext30: histogram(p, MONITORING.pAdoptBins),
      remainingStayDays: { ...histogram(rs, MONITORING.remainingStayBins), lowerBoundOnly },
      photoScore: histogram(ps, MONITORING.photoScoreBins),
    },
  };
}

export function staffFeedback(window: "all_time" | "recent"): StaffFeedback {
  const s = db();
  const since = window === "recent" ? addDays(todayInChicago(), -MONITORING.feedbackRecentDays) : "";
  const ev = s.events.filter((e) => e.timestamp.slice(0, 10) >= since);
  const published = ev.filter((e) => e.eventType === "intake_published").length;
  const rate = (field: EditField) => {
    const edited = ev.filter((e) => e.eventType === "intake_edit" && e.field === field).length;
    return { edited, total: published, rate: published ? edited / published : null };
  };
  const sugg = (source: "rule" | "staff") => {
    const all = [...s.animals.values()].flatMap((a) => a.suggestions).filter((x) => x.sourceInfo.source === source);
    const staffResolved = all.filter((x) => x.resolvedBy === "staff");
    return {
      done: staffResolved.filter((x) => x.status === "done").length,
      dismissed: staffResolved.filter((x) => x.status === "dismissed").length,
      open: all.filter((x) => x.status === "open").length,
    };
  };
  return { window, publishedIntakes: published, edits: { breed: rate("breed"), species: rate("species"), isMixed: rate("isMixed"), coverPhoto: rate("coverPhoto") }, suggestions: { rule: sugg("rule"), staff: sugg("staff") } };
}

// ---------- shelter ----------
export const getShelter = () => structuredClone(db().shelter);
export function putShelter(body: Record<string, unknown>): Shelter {
  const fields: string[] = [];
  const str = (k: string, max: number) => {
    const v = body[k];
    if (v === null || v === undefined || v === "") return null;
    if (typeof v !== "string" || v.length > max) fields.push(k);
    return typeof v === "string" ? v.trim() : null;
  };
  const name = str("name", 100);
  if (!name) fields.push("name");
  const email = str("email", 254);
  if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) fields.push("email");
  const website = str("website", 1000);
  if (website && !/^https?:\/\/\S+$/.test(website)) fields.push("website");
  const next: Shelter = {
    name, address: str("address", 1000), phone: str("phone", 1000), email, openingHours: str("openingHours", 1000),
    website, description: str("description", 1000), updatedAt: nowIso(),
  };
  if (fields.length) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", [...new Set(fields)]);
  db().shelter = next;
  return structuredClone(next);
}

// ---------- login (draft, contract §3.3) ----------
const SESSION_HOURS = 8;
export function login(body: { email?: unknown; password?: unknown }): LoginResponse {
  const fields: string[] = [];
  if (typeof body.email !== "string" || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(body.email.trim())) fields.push("email");
  if (typeof body.password !== "string" || body.password.length === 0) fields.push("password");
  if (fields.length) throw new MockHttpError(422, "VALIDATION_ERROR", "Invalid request.", fields);
  return {
    token: `mock-${crypto.randomUUID()}`,
    expiresAt: new Date(Date.now() + SESSION_HOURS * 3600_000).toISOString(),
    staff: { name: "Jessica Martinez", role: "Staff Intake Lead", organizationName: getShelter().name },
  };
}
