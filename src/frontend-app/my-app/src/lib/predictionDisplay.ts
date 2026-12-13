// src/lib/predictionDisplay.ts
// How prediction values and statuses are shown (contract §5.2). Every status maps to explicit
// text — never blank or 0. No thresholds or colour scales on the values themselves.
// Meaning-changing wording ("At least N days", "Outside model range", "Over 60 days in shelter") is shown directly.

import type { AdoptionPrediction, PhotoScore, PredictionStatus, RemainingStayPrediction } from "@/types/api";

export type Tone = "value" | "muted" | "warning" | "error";

export interface Display {
  text: string;
  sub: string | null;
  tone: Tone;
}

const REASONS: Record<string, string> = {
  animal_exited: "Animal has left the shelter",
  days_in_shelter_gt_60: "Over 60 days in shelter",
  timeout: "Model service timed out",
  upstream_503: "Model service unavailable",
  mock_no_model: "Mock mode: no model output for this record",
  not_rated: "Photo not rated yet",
  pending: "Scoring in progress",
};

export function reasonText(reason: string | null): string | null {
  if (!reason) return null;
  return REASONS[reason] ?? reason.replace(/_/g, " ");
}

export function formatPercent(p: number): string {
  if (p > 0 && p < 0.005) return "<1%";
  if (p < 1 && p > 0.995) return ">99%";
  return `${Math.round(p * 100)}%`;
}

const days = (n: number) => `${n} ${n === 1 ? "day" : "days"}`;

// "47 days" (the model's median, a whole number of days) or "At least 30 days" — a lower bound
// is never shown as an exact number
export function formatRemaining(
  r: Pick<RemainingStayPrediction, "estimatedDays" | "exceedsPredictionWindow" | "lowerBoundDays">
): string | null {
  if (r.exceedsPredictionWindow && r.lowerBoundDays !== null) return `At least ${days(r.lowerBoundDays)}`;
  if (r.estimatedDays !== null) return days(r.estimatedDays);
  return null;
}

export const formatPhotoScore = (score: number) => `${Math.round(score)} / 100`;

// "american_pit_bull_terrier" → "American Pit Bull Terrier"
export function formatOxfordBreed(name: string): string {
  return name
    .split("_")
    .filter(Boolean)
    .map((w) => w[0].toUpperCase() + w.slice(1))
    .join(" ");
}

export function statusDisplay(status: PredictionStatus, reason: string | null): Display {
  switch (status) {
    case "outside_model_window":
      return { text: "Outside model range", sub: "Over 60 days in shelter", tone: "muted" };
    case "no_photo":
      return { text: "No photo", sub: null, tone: "muted" };
    case "not_available":
      return { text: "Not available", sub: reasonText(reason), tone: "muted" };
    case "model_error":
      return { text: "Model error", sub: reasonText(reason), tone: "error" };
    case "ok":
      return { text: "No value returned", sub: null, tone: "error" };
  }
}

function withValue(text: string, status: PredictionStatus, reason: string | null, valueDay: number | null, currentDay: number | null): Display {
  const dayNote = valueDay !== null ? `day ${valueDay}` : "an earlier run";
  if (status === "model_error") return { text, sub: `Last result (${dayNote}); latest update failed`, tone: "warning" };
  if (status === "not_available") {
    return { text, sub: reason === "animal_exited" ? `Last result before exit (${dayNote})` : reasonText(reason), tone: "muted" };
  }
  if (valueDay !== null && currentDay !== null && valueDay !== currentDay) return { text, sub: `As of day ${valueDay}`, tone: "value" };
  return { text, sub: null, tone: "value" };
}

export function displayAdoption(a: AdoptionPrediction, currentDay: number | null): Display {
  if (a.pAdoptNext30 === null) return statusDisplay(a.status, a.reason);
  return withValue(formatPercent(a.pAdoptNext30), a.status, a.reason, a.daysInShelter, currentDay);
}

export function displayRemaining(r: RemainingStayPrediction, currentDay: number | null): Display {
  const text = formatRemaining(r);
  if (text === null) return statusDisplay(r.status, r.reason);
  return withValue(text, r.status, r.reason, r.daysInShelter, currentDay);
}

export function displayPhotoScore(s: PhotoScore): Display {
  if (s.displayScore === null) return statusDisplay(s.status, s.reason);
  return withValue(formatPhotoScore(s.displayScore), s.status, s.reason, null, null);
}
