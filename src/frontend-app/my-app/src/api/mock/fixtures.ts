// src/api/mock/fixtures.ts
// Mock data for VITE_API_MODE=mock. Covers every prediction status in contract §6.
//
// Where the numbers come from (do not change without a source):
// - Austin (lgbm / cox_cs): the four REAL Cloud Run results in MS3 README §2.4, all for the
//   same intake record (src/deploy/cloud-run/austin/sample_request.json):
//     d=0  → p 0.218804, median 28 days
//     d=14 → p 0.259597 (§5.1 full precision 0.25959706954006706), median 47 days
//     d=30 → p 0.243357, median 46 days
//     d=60 → p 0.229983, beyond the 90-day grid → lower bound 30 days ("At least 30 days")
//   Caveat: those requests used intake_month=3. Fixture intake dates are set relative to
//   today so that days_in_shelter matches d, so the displayed intake month can differ from 3.
// - Pawpularity: the REAL MS2 CLI output 41.17948804694
//   (docs/evidence/ms2/pawpularity-20261022/logs/prediction-success.log). Used for one photo only.
// - Breed: ILLUSTRATIVE ONLY. No captured module-API breed response exists yet (contract T10).
//   Class names are real Oxford-IIIT classes and the assessment follows the code's own policy
//   (breed-uncertainty-v1: top-1 < 0.65 or margin < 0.20 → uncertain), but the probabilities
//   are made up for UI testing. Replace once a real response is captured.

import type {
  AdoptionPrediction,
  Animal,
  BreedAssessment,
  BreedCandidate,
  BreedPrediction,
  IntakeRecord,
  Photo,
  PhotoScorePrediction,
  RemainingStayPrediction,
} from "@/api/types";
import { addDays, monthOf } from "@/lib/chicagoDate";

// ---------- Real Austin outputs (README §2.4) ----------

const SAMPLE_INTAKE: IntakeRecord = {
  species: "Dog",
  intake_type: "Stray",
  intake_condition: null,
  sex_at_intake: "Male",
  breed_at_intake: "American Pit Bull Terrier",
  color_at_intake: "White",
  age_days_approx: 730,
};

interface AustinResult {
  p: number;
  estimated_days: number | null;
  lower_bound_days: number | null;
}

export const REAL_AUSTIN_RESULTS: Record<0 | 14 | 30 | 60, AustinResult> = {
  0: { p: 0.218804, estimated_days: 28, lower_bound_days: null },
  14: { p: 0.25959706954006706, estimated_days: 47, lower_bound_days: null },
  30: { p: 0.243357, estimated_days: 46, lower_bound_days: null },
  60: { p: 0.229983, estimated_days: null, lower_bound_days: 30 },
};

const MEANING = "Estimated photo/profile engagement; not adoption probability.";
const REAL_PAWPULARITY = 41.17948804694;
const BREED_POLICY = { version: "breed-uncertainty-v1", min_top1_probability: 0.65, min_top1_margin: 0.2 };

// ---------- Builders (exported for the mock client) ----------

export function adoption(
  status: AdoptionPrediction["status"],
  reason: string | null,
  computedAt: string | null,
  d: number | null,
  r: AustinResult | null
): AdoptionPrediction {
  return {
    status,
    reason,
    model: "lgbm",
    computed_at: computedAt,
    p_adopt_next30: r ? r.p : null,
    horizon_days: r ? 30 : null,
    days_in_shelter: r ? d : null,
  };
}

export function remaining(
  status: RemainingStayPrediction["status"],
  reason: string | null,
  computedAt: string | null,
  d: number | null,
  r: AustinResult | null
): RemainingStayPrediction {
  return {
    status,
    reason,
    model: "cox_cs",
    computed_at: computedAt,
    statistic: "median",
    endpoint: "any_exit",
    estimated_days: r ? r.estimated_days : null,
    exceeds_prediction_window: r ? r.lower_bound_days !== null : null,
    lower_bound_days: r ? r.lower_bound_days : null,
    days_in_shelter: r ? d : null,
  };
}

export function emptyBreed(status: BreedPrediction["status"], reason: string | null, photoId: string | null): BreedPrediction {
  return {
    status,
    reason,
    model: "efficientnet_b3",
    computed_at: null,
    photo_id: photoId,
    model_version: null,
    dataset_version: null,
    predictions: null,
    assessment: null,
  };
}

export function emptyPhotoScore(
  status: PhotoScorePrediction["status"],
  reason: string | null,
  photoId: string | null
): PhotoScorePrediction {
  return {
    status,
    reason,
    model: "pawpularity_baseline_v1",
    computed_at: null,
    photo_id: photoId,
    display_score_1_100: null,
    pawpularity_prediction_raw: null,
    meaning: null,
    population: "petfinder_my",
  };
}

// Same rule as assess_uncertainty() in src/model-deploy/breed_identification/predict.py
function assess(candidates: BreedCandidate[]): BreedAssessment {
  const top1 = candidates[0].probability;
  const top2 = candidates[1]?.probability ?? 0;
  const margin = top1 - top2;
  const reason_codes: BreedAssessment["reason_codes"] = [];
  if (top1 < BREED_POLICY.min_top1_probability) reason_codes.push("low_top1_confidence");
  if (margin < BREED_POLICY.min_top1_margin) reason_codes.push("small_top2_margin");
  const uncertain = reason_codes.length > 0;
  return {
    status: uncertain ? "uncertain" : "candidate",
    is_uncertain: uncertain,
    requires_human_review: uncertain,
    display_label: uncertain ? "Possibly mixed breed / uncertain" : null,
    reason_codes,
    top1_probability: top1,
    top1_margin: margin,
    policy: BREED_POLICY,
  };
}

// ILLUSTRATIVE breed result (see header)
function illustrativeBreed(photoId: string, computedAt: string, candidates: BreedCandidate[]): BreedPrediction {
  return {
    status: "ok",
    reason: null,
    model: "efficientnet_b3",
    computed_at: computedAt,
    photo_id: photoId,
    model_version: null,
    dataset_version: "oxford_clean_split_v1",
    predictions: candidates,
    assessment: assess(candidates),
  };
}

function realPhotoScore(photoId: string, computedAt: string): PhotoScorePrediction {
  return {
    status: "ok",
    reason: null,
    model: "pawpularity_baseline_v1",
    computed_at: computedAt,
    photo_id: photoId,
    display_score_1_100: REAL_PAWPULARITY,
    pawpularity_prediction_raw: REAL_PAWPULARITY,
    meaning: MEANING,
    population: "petfinder_my",
  };
}

// ---------- Fixture animals ----------

interface FixtureSpec {
  id: string;
  name: string;
  d: number; // days in shelter today (for exited: days at exit)
  exitedDaysAgo?: number;
  intake: IntakeRecord;
  austin: (now: string, yesterday: string) => { adoption: AdoptionPrediction; remaining: RemainingStayPrediction };
  photo?: {
    file: string;
    breed: (photoId: string, now: string) => BreedPrediction;
    score: (photoId: string, now: string) => PhotoScorePrediction;
  };
  profile?: Animal["profile"];
}

const okAustin = (d: 0 | 14 | 30 | 60) => (now: string) => ({
  adoption: adoption("ok", null, now, d, REAL_AUSTIN_RESULTS[d]),
  remaining: remaining("ok", null, now, d, REAL_AUSTIN_RESULTS[d]),
});

const SPECS: FixtureSpec[] = [
  {
    // status ok, d = 0; photo with real Pawpularity + illustrative uncertain breed
    id: "an_1001",
    name: "Rex",
    d: 0,
    intake: SAMPLE_INTAKE,
    austin: okAustin(0),
    photo: {
      file: "/animals/3987.jpg",
      breed: (id, now) =>
        illustrativeBreed(id, now, [
          { breed: "american_pit_bull_terrier", probability: 0.52 },
          { breed: "staffordshire_bull_terrier", probability: 0.31 },
          { breed: "american_bulldog", probability: 0.08 },
        ]),
      score: realPhotoScore,
    },
    profile: { behavior_notes: "Playful, walks well on a leash.", good_with_kids: "yes" },
  },
  {
    // status ok, d = 14; illustrative confident breed; photo score model_error (no previous value)
    id: "an_1002",
    name: "Biscuit",
    d: 14,
    intake: SAMPLE_INTAKE,
    austin: okAustin(14),
    photo: {
      file: "/animals/4201.jpg",
      breed: (id, now) =>
        illustrativeBreed(id, now, [
          { breed: "beagle", probability: 0.91 },
          { breed: "basset_hound", probability: 0.05 },
          { breed: "english_setter", probability: 0.01 },
        ]),
      score: (id) => emptyPhotoScore("model_error", "timeout", id),
    },
  },
  {
    // status ok, d = 30; no photo
    id: "an_1003",
    name: "Pepper",
    d: 30,
    intake: SAMPLE_INTAKE,
    austin: okAustin(30),
  },
  {
    // status ok, d = 60, exceeds_prediction_window → "≥ 30 days"; module API down
    id: "an_1004",
    name: "Bruno",
    d: 60,
    intake: SAMPLE_INTAKE,
    austin: okAustin(60),
    photo: {
      file: "/animals/4455.jpg",
      breed: (id) => emptyBreed("model_error", "upstream_503", id),
      score: (id) => emptyPhotoScore("model_error", "upstream_503", id),
    },
  },
  {
    // model_error today, last successful result (d = 14, yesterday's run when d was 14) retained
    id: "an_1005",
    name: "Luna",
    d: 15,
    intake: SAMPLE_INTAKE,
    austin: (_now, yesterday) => ({
      adoption: adoption("model_error", "timeout", yesterday, 14, REAL_AUSTIN_RESULTS[14]),
      remaining: remaining("model_error", "timeout", yesterday, 14, REAL_AUSTIN_RESULTS[14]),
    }),
  },
  {
    // d = 75 → outside_model_window (Austin not called)
    id: "an_1006",
    name: "Shadow",
    d: 75,
    intake: {
      species: "Cat",
      intake_type: "Owner Surrender",
      intake_condition: "Normal",
      sex_at_intake: "Female",
      breed_at_intake: "Domestic Shorthair",
      color_at_intake: "Black",
      age_days_approx: 1095,
    },
    austin: () => ({
      adoption: adoption("outside_model_window", "days_in_shelter_gt_60", null, null, null),
      remaining: remaining("outside_model_window", "days_in_shelter_gt_60", null, null, null),
    }),
    photo: {
      file: "/animals/4309.jpg",
      breed: (id, now) =>
        illustrativeBreed(id, now, [
          { breed: "Bombay", probability: 0.44 },
          { breed: "Russian_Blue", probability: 0.39 },
          { breed: "British_Shorthair", probability: 0.07 },
        ]),
      score: (id) => emptyPhotoScore("model_error", "timeout", id),
    },
  },
  {
    // age_days_approx null (and other unknowns); first Austin call failed → model_error, no values; no photo
    id: "an_1007",
    name: "Mochi",
    d: 3,
    intake: {
      species: "Cat",
      intake_type: "Stray",
      intake_condition: null,
      sex_at_intake: "Unknown",
      breed_at_intake: null,
      color_at_intake: null,
      age_days_approx: null,
    },
    austin: () => ({
      adoption: adoption("model_error", "timeout", null, null, null),
      remaining: remaining("model_error", "timeout", null, null, null),
    }),
  },
  {
    // exited 2 days ago after 30 days → not_available (animal_exited), last values kept
    id: "an_1008",
    name: "Sunny",
    d: 30,
    exitedDaysAgo: 2,
    intake: SAMPLE_INTAKE,
    austin: (now) => ({
      adoption: adoption("not_available", "animal_exited", now, 30, REAL_AUSTIN_RESULTS[30]),
      remaining: remaining("not_available", "animal_exited", now, 30, REAL_AUSTIN_RESULTS[30]),
    }),
  },
];

// Build a fresh fixture database relative to `today` (America/Chicago date)
export function buildFixtureAnimals(today: string, nowIso: string): Animal[] {
  const yesterdayIso = new Date(Date.parse(nowIso) - 86_400_000).toISOString();
  return SPECS.map((spec) => {
    const exitDate = spec.exitedDaysAgo !== undefined ? addDays(today, -spec.exitedDaysAgo) : null;
    const intakeDate = addDays(exitDate ?? today, -spec.d);
    const photos: Photo[] = spec.photo
      ? [
          {
            photo_id: `ph_${spec.id.slice(3)}_1`,
            url: spec.photo.file,
            content_type: "image/jpeg",
            uploaded_at: nowIso,
            breed: spec.photo.breed(`ph_${spec.id.slice(3)}_1`, nowIso),
            photo_score: spec.photo.score(`ph_${spec.id.slice(3)}_1`, nowIso),
          },
        ]
      : [];
    const cover = photos[0] ?? null;
    const austin = spec.austin(nowIso, yesterdayIso);
    return {
      animal_id: spec.id,
      episode_id: `ep_${spec.id.slice(3)}`,
      name: spec.name,
      status: exitDate ? "exited" : "in_care",
      exit_date: exitDate,
      intake_date: intakeDate,
      intake: { ...spec.intake },
      intake_month: monthOf(intakeDate),
      days_in_shelter: spec.d,
      photos,
      cover_photo_id: cover?.photo_id ?? null,
      profile: spec.profile ?? null,
      predictions: {
        computed_for_date: today,
        days_in_shelter: spec.d,
        adoption_30d: austin.adoption,
        remaining_stay: austin.remaining,
        breed: cover ? cover.breed : emptyBreed("no_photo", null, null),
        photo_score: cover ? cover.photo_score : emptyPhotoScore("no_photo", null, null),
      },
      created_at: nowIso,
      updated_at: nowIso,
    };
  });
}
