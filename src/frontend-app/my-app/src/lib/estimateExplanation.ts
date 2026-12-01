// The mock BFF explains only the same displayed Austin outputs as the live feature.
// No new predictions, animal names, or causes are inferred here.
import type { Animal, Predictions } from "@/types/api";
import { formatPercent, formatRemaining } from "./predictionDisplay.ts";

type Snapshot = Pick<Animal, "id" | "revision" | "daysInShelter" | "status"> & {
  predictions: Pick<Predictions, "adoption30d" | "remainingStay">;
};

export interface ExplanationResponse {
  explanation: string;
  source: "llm" | "template";
  animalRevision: number;
  daysInShelter: number | null;
}

const nonnegativeDay = (value: number | null): value is number =>
  value !== null && Number.isInteger(value) && value >= 0;

export function currentEstimateFacts(animal: Snapshot) {
  const adoption = animal.predictions.adoption30d;
  const stay = animal.predictions.remainingStay;
  const d = animal.daysInShelter;
  const eligible = animal.status === "in_care" && nonnegativeDay(d) && d <= 60;
  const hasAdoption = eligible && adoption.status === "ok" && adoption.daysInShelter === d
    && adoption.horizonDays === 30 && adoption.pAdoptNext30 !== null
    && Number.isFinite(adoption.pAdoptNext30) && adoption.pAdoptNext30 >= 0 && adoption.pAdoptNext30 <= 1;
  const hasStay = eligible && stay.status === "ok" && stay.daysInShelter === d
    && stay.statistic === "median" && stay.endpoint === "any_exit"
    && (stay.exceedsPredictionWindow === true
      ? stay.estimatedDays === null && nonnegativeDay(stay.lowerBoundDays) && stay.lowerBoundDays === 90 - d
      : stay.exceedsPredictionWindow === false && stay.lowerBoundDays === null
        && nonnegativeDay(stay.estimatedDays) && stay.estimatedDays <= 90 - d);
  return { hasAdoption, hasStay };
}

export function mockEstimateExplanation(animal: Snapshot): ExplanationResponse {
  const { hasAdoption, hasStay } = currentEstimateFacts(animal);
  const a = animal.predictions.adoption30d;
  const r = animal.predictions.remainingStay;
  const adoption = hasAdoption && a.pAdoptNext30 !== null
    ? `Given that the animal is still in care, its estimated chance of adoption in the next 30 days is ${formatPercent(a.pAdoptNext30)}.`
    : "There is no current 30-day adoption estimate.";
  let stay = "There is no current remaining-stay estimate.";
  if (hasStay) {
    const value = formatRemaining(r)!;
    stay = r.exceedsPredictionWindow
      ? `The model can only give a lower bound for the median remaining stay: ${value.toLowerCase()}. No exact duration is available.`
      : `The estimated median time remaining until the animal leaves the shelter is ${value}.`;
    stay += " Leaving can mean adoption, transfer, or another exit; this is not a promised adoption date.";
  }
  return { explanation: `${adoption} ${stay}`, source: "template",
    animalRevision: animal.revision ?? 0, daysInShelter: animal.daysInShelter };
}

// Remount the request state when any result shown above the button changes, even
// if an older integration doesn't expose a revision in its GET response.
export function estimateSnapshotKey(animal: Snapshot): string {
  const { adoption30d: a, remainingStay: r } = animal.predictions;
  return JSON.stringify([animal.id, animal.revision ?? null, animal.status, animal.daysInShelter,
    a.status, a.reason, a.daysInShelter, a.horizonDays, a.pAdoptNext30,
    r.status, r.reason, r.daysInShelter, r.endpoint, r.statistic, r.estimatedDays,
    r.exceedsPredictionWindow, r.lowerBoundDays]);
}

export function readExplanation(raw: unknown, animal: Snapshot): ExplanationResponse {
  if (!raw || typeof raw !== "object") throw new Error("The explanation could not be read. Please try again.");
  const r = raw as Partial<ExplanationResponse>;
  if ((r.source !== "llm" && r.source !== "template") ||
      typeof r.explanation !== "string" || !r.explanation.trim() ||
      !Number.isInteger(r.animalRevision) || typeof r.animalRevision !== "number" ||
      !Number.isInteger(r.daysInShelter) || typeof r.daysInShelter !== "number") {
    throw new Error("The explanation could not be read. Please try again.");
  }
  if (r.daysInShelter !== animal.daysInShelter || (animal.revision !== undefined && animal.revision !== r.animalRevision)) {
    throw new Error("These estimates have changed. Refresh the animal details before trying again.");
  }
  return { source: r.source, explanation: r.explanation.trim(), animalRevision: r.animalRevision, daysInShelter: r.daysInShelter };
}
