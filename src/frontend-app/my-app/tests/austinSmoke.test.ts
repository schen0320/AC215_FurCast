// The live Cloud Run /predict response (captured by the Phase 4 smoke test, README §2.2 curl)
// must map 1:1 into the contract's AdoptionPrediction / RemainingStayPrediction (contract §6.1–6.2).
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { REPO_ROOT, validate } from "./contractSchema";

const evidence = JSON.parse(
  readFileSync(resolve(REPO_ROOT, "docs/evidence/ms4/frontend/austin_cloud_run_smoke.json"), "utf8")
);
const body = evidence.predict.body;

describe("Austin Cloud Run response vs contract", () => {
  it("has exactly the PredictionOutput fields", () => {
    expect(Object.keys(body).sort()).toEqual(
      ["days_in_shelter", "episode_id", "horizon_days", "p_adopt_next30", "remaining_stay"].sort()
    );
    expect(Object.keys(body.remaining_stay).sort()).toEqual(
      ["endpoint", "estimated_days", "exceeds_prediction_window", "lower_bound_days", "statistic"].sort()
    );
  });

  it("matches the README §5.1 values", () => {
    expect(body.p_adopt_next30).toBe(0.25959706954006706);
    expect(body.remaining_stay.estimated_days).toBe(47);
  });

  it("maps into the contract sub-objects without renaming", () => {
    const common = { status: "ok", reason: null, computed_at: evidence.captured_at_utc };
    const adoption = {
      ...common,
      model: "lgbm",
      p_adopt_next30: body.p_adopt_next30,
      horizon_days: body.horizon_days,
      days_in_shelter: body.days_in_shelter,
    };
    const remaining = { ...common, model: "cox_cs", ...body.remaining_stay, days_in_shelter: body.days_in_shelter };
    expect(validate("AdoptionPrediction", adoption)).toEqual([]);
    expect(validate("RemainingStayPrediction", remaining)).toEqual([]);
  });
});
