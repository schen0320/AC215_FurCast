// src/lib/predictionDisplay.ts
// Pure display logic for prediction sub-objects (contract §6). Every status maps to explicit
// text — never a blank or a 0. No thresholds, tiers or colours based on the values.

import type {
  AdoptionPrediction,
  BreedPrediction,
  PhotoScorePrediction,
  PredictionStatus,
  RemainingStayPrediction,
} from "@/api/types";

export type Tone = "value" | "muted" | "warning" | "error";

export interface Display {
  text: string; // main text
  sub: string | null; // secondary line (as-of / reason)
  tone: Tone;
}

const REASON_TEXT: Record<string, string> = {
  animal_exited: "Animal has left the shelter",
  mock_mode: "Not scored in mock mode (no model)",
  not_configured: "Model service not configured",
  days_in_shelter_gt_60: "Outside model range (> 60 days)",
  timeout: "Model service timed out",
  upstream_503: "Model service unavailable",
};

export function reasonText(reason: string | null): string | null {
  if (!reason) return null;
  return REASON_TEXT[reason] ?? reason.replace(/_/g, " ");
}

// ---------- value formatting ----------

export function formatPercent(p: number): string {
  if (p > 0 && p < 0.005) return "<1%";
  if (p < 1 && p > 0.995) return ">99%";
  return `${Math.round(p * 100)}%`;
}

const days = (n: number) => `${n} ${n === 1 ? "day" : "days"}`;

// "≈ 47 days" or "≥ 30 days" (never an exact number beyond the window)
export function formatRemaining(r: Pick<RemainingStayPrediction, "estimated_days" | "exceeds_prediction_window" | "lower_bound_days">): string | null {
  if (r.exceeds_prediction_window && r.lower_bound_days !== null) return `≥ ${days(r.lower_bound_days)}`;
  if (r.estimated_days !== null) return `≈ ${days(r.estimated_days)}`;
  return null;
}

export function formatPhotoScore(score: number): string {
  return `${Math.round(score)} / 100`;
}

// "american_pit_bull_terrier" → "American Pit Bull Terrier"; "British_Shorthair" → "British Shorthair"
export function formatBreedName(name: string): string {
  return name
    .split("_")
    .filter(Boolean)
    .map((w) => w[0].toUpperCase() + w.slice(1))
    .join(" ");
}

// ---------- status without a value ----------

export function statusDisplay(status: PredictionStatus, reason: string | null): Display {
  switch (status) {
    case "outside_model_window":
      return { text: "Outside model range", sub: "> 60 days in shelter", tone: "muted" };
    case "no_photo":
      return { text: "No photo", sub: null, tone: "muted" };
    case "not_available":
      return { text: "Not available", sub: reasonText(reason), tone: "muted" };
    case "model_error":
      return { text: "Model error", sub: reasonText(reason), tone: "error" };
    case "ok":
      // ok without a value violates the contract; still show something explicit
      return { text: "No value returned", sub: null, tone: "error" };
  }
}

// A value exists: decide the secondary line from status and the day it was computed for
function withValue(
  text: string,
  status: PredictionStatus,
  reason: string | null,
  valueDay: number | null,
  currentDay: number | null
): Display {
  const dayNote = valueDay !== null ? `day ${valueDay}` : "an earlier run";
  if (status === "model_error") {
    return { text, sub: `Last result (${dayNote}); latest update failed`, tone: "warning" };
  }
  if (status === "not_available") {
    return { text, sub: reason === "animal_exited" ? `Last result before exit (${dayNote})` : reasonText(reason), tone: "muted" };
  }
  if (valueDay !== null && currentDay !== null && valueDay !== currentDay) {
    return { text, sub: `As of day ${valueDay}`, tone: "value" };
  }
  return { text, sub: null, tone: "value" };
}

// ---------- per model ----------

export function displayAdoption(a: AdoptionPrediction, currentDay: number | null): Display {
  if (a.p_adopt_next30 === null) return statusDisplay(a.status, a.reason);
  return withValue(formatPercent(a.p_adopt_next30), a.status, a.reason, a.days_in_shelter, currentDay);
}

export function displayRemaining(r: RemainingStayPrediction, currentDay: number | null): Display {
  const text = formatRemaining(r);
  if (text === null) return statusDisplay(r.status, r.reason);
  return withValue(text, r.status, r.reason, r.days_in_shelter, currentDay);
}

export function displayPhotoScore(s: PhotoScorePrediction): Display {
  if (s.display_score_1_100 === null) return statusDisplay(s.status, s.reason);
  return withValue(formatPhotoScore(s.display_score_1_100), s.status, s.reason, null, null);
}

export function displayBreedTop1(b: BreedPrediction): Display {
  const top = b.predictions?.[0];
  if (!top) return statusDisplay(b.status, b.reason);
  const base = withValue(formatBreedName(top.breed), b.status, b.reason, null, null);
  if (base.sub === null && b.assessment?.is_uncertain) {
    return { ...base, sub: b.assessment.display_label ?? "Uncertain — staff review" };
  }
  return base;
}
