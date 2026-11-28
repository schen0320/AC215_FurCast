// src/lib/modelCopy.ts
// Short explanatory copy for each model card. Wording is condensed from the MS3 README
// (§1.1, §1.5), docs/pawpularity_handoff.md and docs/breed_identification_model_report.md.
// Full metrics come from GET /models (src/api/mock/modelCatalog.json in mock mode).

import type { ModelKey } from "@/api/types";

export interface ModelCopy {
  title: string;
  modelName: string;
  predicts: string;
  population: string;
  notes: string[];
}

export const DISCLAIMER =
  "FurCast is a research prototype. Its scores support inspection and experimentation, not automated shelter decisions or guarantees of adoption.";

export const MODEL_COPY: Record<ModelKey, ModelCopy> = {
  adoption_30d: {
    title: "Adoption in the next 30 days",
    modelName: "lgbm — LightGBM landmark model (W&B dgc7360k)",
    predicts:
      "Probability that the animal is adopted within the next 30 days, given it is still in care today. It is not the probability of eventual adoption.",
    population: "Austin Animal Center (Austin, Texas, US), cats and dogs",
    notes: [
      "The prediction is recomputed as days in shelter increase, so it changes over time.",
      "On validation it under-predicts adoption at intake by about 4 percentage points on average.",
    ],
  },
  remaining_stay: {
    title: "Median remaining stay",
    modelName: "cox_cs — cause-specific Cox model (M1.joblib, W&B jdimt3hz)",
    predicts:
      "Median number of additional days until the animal leaves the shelter by any route (adoption, transfer, return to owner, …) — not until adoption.",
    population: "Austin Animal Center (Austin, Texas, US), cats and dogs",
    notes: [
      "The prediction is recomputed as days in shelter increase, so it changes over time.",
      "On validation the median tends to be too long at intake and too short for animals still in care around day 30.",
      "The model's curve ends at day 90; beyond it only a lower bound is shown (≥ N days).",
      "Not computed for animals in care more than 60 days.",
    ],
  },
  photo_score: {
    title: "Photo score (Pawpularity)",
    modelName: "Frozen EfficientNet-B0 + Ridge (pawpularity baseline_v1)",
    predicts:
      "Estimated photo/profile engagement on a 1–100 scale. It describes how appealing the photo is — it is not an adoption probability.",
    population: "PetFinder.my (Malaysia) listing photos — not Austin shelter animals",
    notes: [
      "Validation error is about 14 points (MAE), so small differences are not meaningful.",
      "Not adoption probability, adoption speed or length of stay.",
    ],
  },
  breed: {
    title: "Breed candidates",
    modelName: "EfficientNet-B3 (oxford_b3_v1)",
    predicts: "Top-3 breed candidates from the cover photo, with the model's own uncertainty check.",
    population: "Oxford-IIIT Pet: 37 cat and dog breeds (mostly purebred pet photos)",
    notes: [
      "Cannot reliably identify mixed breeds or breeds outside its 37 classes.",
      "Scores are not proof of ancestry; staff confirm the breed.",
      "Not used as a model input — breed at intake is entered by staff.",
    ],
  },
};
