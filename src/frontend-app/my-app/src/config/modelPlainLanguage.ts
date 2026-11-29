// src/config/modelPlainLanguage.ts
// Plain-language summaries for the Model Monitoring cards ("What it tells you / How accurate /
// What to watch"). Every number here is one of the metrics already in GET /models
// (src/mocks/fixtures/modelCatalog.json ← contract §8.1); no new figures.

import type { ModelKey } from "@/types/api";

export interface PlainLanguage {
  title: string;
  tellsYou: string;
  accuracy: string;
  watchOut: string;
}

export const MODEL_PLAIN_LANGUAGE: Record<ModelKey, PlainLanguage> = {
  adoption30d: {
    title: "Adoption in the next 30 days",
    tellsYou: "The chance that this animal is adopted within the next 30 days, given it is still in the shelter today.",
    accuracy:
      "Compare an animal that was adopted within 30 days with one that was not: about 81% of the time the model gives the adopted one the higher chance (AUC 0.814).",
    watchOut: "At intake it underestimates the chance of adoption by about 4 percentage points on average (CITL −0.039).",
  },
  remainingStay: {
    title: "Estimated remaining stay",
    tellsYou: "How many more days the animal is likely to stay — until it leaves by any route (adoption, transfer, …), not only adoption.",
    accuracy: "It ranks which animals will leave sooner better than chance (c-index 0.585; 0.5 would be random).",
    watchOut: "At intake its estimates run long (0.364, target 0.5); around day 30 they run short (0.569).",
  },
  photoScore: {
    title: "Photo score",
    tellsYou: "How appealing the photo is, on a 1–100 scale. This score is not an adoption probability.",
    accuracy: "On average it is off by about 14 points out of 100 — slightly better than giving every photo the same score (15.9).",
    watchOut: "Trained on PetFinder.my listing photos from Malaysia, not on this shelter's animals.",
  },
  breed: {
    title: "Breed identification",
    tellsYou: "The three most likely breeds for the animal in the cover photo.",
    accuracy: "On Oxford-IIIT test photos it is right 93.8% of the time, and the right breed is in its top 3 99.3% of the time.",
    watchOut: "It only knows 37 breeds and has not been checked on shelter photos.",
  },
};
