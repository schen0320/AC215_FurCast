// Display logic: percentages, "≥" lower bounds, and an explicit display for every status.
import { describe, expect, it } from "vitest";
import type { PredictionStatus } from "@/api/types";
import { adoption, emptyBreed, emptyPhotoScore, remaining, REAL_AUSTIN_RESULTS } from "@/api/mock/fixtures";
import {
  displayAdoption,
  displayBreedTop1,
  displayPhotoScore,
  displayRemaining,
  formatBreedName,
  formatPercent,
  formatRemaining,
  statusDisplay,
} from "@/lib/predictionDisplay";

const NOW = "2026-11-28T18:00:00Z";
const STATUSES: PredictionStatus[] = ["ok", "not_available", "outside_model_window", "no_photo", "model_error"];

describe("formatting", () => {
  it("formats probabilities as whole percentages", () => {
    expect(formatPercent(0.25959706954006706)).toBe("26%");
    expect(formatPercent(0.218804)).toBe("22%");
    expect(formatPercent(0)).toBe("0%");
    expect(formatPercent(0.003)).toBe("<1%");
    expect(formatPercent(0.999)).toBe(">99%");
    expect(formatPercent(1)).toBe("100%");
  });

  it("shows a lower bound with ≥ and never as an exact number", () => {
    const r = remaining("ok", null, NOW, 60, REAL_AUSTIN_RESULTS[60]);
    expect(formatRemaining(r)).toBe("≥ 30 days");
    expect(displayRemaining(r, 60).text).toBe("≥ 30 days");
    expect(displayRemaining(r, 60).text).not.toMatch(/≈/);
  });

  it("shows exact medians with ≈", () => {
    expect(formatRemaining(remaining("ok", null, NOW, 14, REAL_AUSTIN_RESULTS[14]))).toBe("≈ 47 days");
    expect(formatRemaining({ estimated_days: 1, exceeds_prediction_window: false, lower_bound_days: null })).toBe("≈ 1 day");
  });

  it("formats Oxford class names", () => {
    expect(formatBreedName("american_pit_bull_terrier")).toBe("American Pit Bull Terrier");
    expect(formatBreedName("British_Shorthair")).toBe("British Shorthair");
  });

  it("rounds the photo score and keeps the /100 scale", () => {
    expect(displayPhotoScore({ ...emptyPhotoScore("ok", null, "p"), display_score_1_100: 41.17948804694 }).text).toBe("41 / 100");
  });
});

describe("every status has an explicit, non-empty display", () => {
  it.each(STATUSES)("%s", (status) => {
    const d = statusDisplay(status, null);
    expect(d.text.trim().length).toBeGreaterThan(0);
    expect(d.text).not.toMatch(/^0/);
  });

  it("outside_model_window says so", () => {
    const a = adoption("outside_model_window", "days_in_shelter_gt_60", null, null, null);
    expect(displayAdoption(a, 75)).toMatchObject({ text: "Outside model range", sub: "> 60 days in shelter" });
    expect(displayRemaining(remaining("outside_model_window", "days_in_shelter_gt_60", null, null, null), 75).text).toBe(
      "Outside model range"
    );
  });

  it("no_photo for photo models", () => {
    expect(displayPhotoScore(emptyPhotoScore("no_photo", null, null)).text).toBe("No photo");
    expect(displayBreedTop1(emptyBreed("no_photo", null, null)).text).toBe("No photo");
  });

  it("model_error without a previous value shows an error, not 0", () => {
    const d = displayAdoption(adoption("model_error", "timeout", null, null, null), 3);
    expect(d).toMatchObject({ text: "Model error", tone: "error" });
  });

  it("model_error with a retained value shows the value and the day it is from", () => {
    const d = displayAdoption(adoption("model_error", "timeout", NOW, 14, REAL_AUSTIN_RESULTS[14]), 15);
    expect(d.text).toBe("26%");
    expect(d.tone).toBe("warning");
    expect(d.sub).toContain("day 14");
  });

  it("not_available after exit keeps the last value, labelled", () => {
    const d = displayRemaining(remaining("not_available", "animal_exited", NOW, 30, REAL_AUSTIN_RESULTS[30]), 30);
    expect(d.text).toBe("≈ 46 days");
    expect(d.sub).toContain("before exit");
  });

  it("ok but computed for an earlier day is labelled 'As of day N'", () => {
    const d = displayAdoption(adoption("ok", null, NOW, 14, REAL_AUSTIN_RESULTS[14]), 15);
    expect(d.sub).toBe("As of day 14");
  });

  it("uncertain breed shows the model's own review label", () => {
    const d = displayBreedTop1({
      ...emptyBreed("ok", null, "p"),
      predictions: [
        { breed: "beagle", probability: 0.5 },
        { breed: "basset_hound", probability: 0.4 },
        { breed: "pug", probability: 0.05 },
      ],
      assessment: {
        status: "uncertain",
        is_uncertain: true,
        requires_human_review: true,
        display_label: "Possibly mixed breed / uncertain",
        reason_codes: ["low_top1_confidence", "small_top2_margin"],
        top1_probability: 0.5,
        top1_margin: 0.1,
        policy: { version: "breed-uncertainty-v1", min_top1_probability: 0.65, min_top1_margin: 0.2 },
      },
    });
    expect(d).toMatchObject({ text: "Beagle", sub: "Possibly mixed breed / uncertain" });
  });
});
