// Run with Node 22.22+ using node --test tests/estimate-explanation.test.mjs.
import assert from "node:assert/strict";
import { test } from "node:test";
import { currentEstimateFacts, estimateSnapshotKey, mockEstimateExplanation, readExplanation } from "../src/lib/estimateExplanation.ts";

function record() {
  return {
    id: "example", revision: 12, daysInShelter: 14, status: "in_care",
    predictions: {
      adoption30d: { status: "ok", daysInShelter: 14, horizonDays: 30, pAdoptNext30: 0.26 },
      remainingStay: { status: "ok", daysInShelter: 14, endpoint: "any_exit", statistic: "median",
        exceedsPredictionWindow: false, lowerBoundDays: null, estimatedDays: 47 }
    }
  };
}

test("demo uses displayed percent and the median to any exit, and is always labelled template", () => {
  const a = record();
  let r = mockEstimateExplanation(a);
  assert.equal(r.source, "template");
  assert.match(r.explanation, /next 30 days is 26%/);
  assert.match(r.explanation, /median.*47 days/);
  assert.match(r.explanation, /not a promised adoption date/);
  a.predictions.adoption30d.pAdoptNext30 = 0.001;
  r = mockEstimateExplanation(a);
  assert.match(r.explanation, /<1%/);
});

test("day 60 gives only a 30-day bound; impossible or inconsistent estimates are never explained", () => {
  const a = record();
  a.daysInShelter = 60;
  Object.assign(a.predictions.remainingStay, {daysInShelter: 60, estimatedDays: null, exceedsPredictionWindow: true, lowerBoundDays: 30});
  assert.match(mockEstimateExplanation(a).explanation, /at least 30 days/);
  assert.doesNotMatch(mockEstimateExplanation(a).explanation, /47 days/);
  a.predictions.remainingStay.estimatedDays = 47;
  assert.match(mockEstimateExplanation(a).explanation, /no current remaining-stay/);
  a.predictions.remainingStay.estimatedDays = null;
  a.predictions.remainingStay.lowerBoundDays = 31;
  assert.match(mockEstimateExplanation(a).explanation, /no current remaining-stay/);
  a.predictions.remainingStay.lowerBoundDays = null;
  assert.match(mockEstimateExplanation(a).explanation, /no current remaining-stay/);
  Object.assign(a.predictions.remainingStay, {estimatedDays: 31, exceedsPredictionWindow: false});
  assert.match(mockEstimateExplanation(a).explanation, /no current remaining-stay/);
});

test("stale, out-of-range or invalid values are not interpreted as current or as zero", () => {
  const a = record();
  a.predictions.adoption30d.status = "model_error";
  a.predictions.remainingStay.daysInShelter = 13;
  assert.deepEqual(currentEstimateFacts(a), {hasAdoption: false, hasStay: false});
  a.predictions.adoption30d.status = "ok";
  a.predictions.adoption30d.pAdoptNext30 = 0;
  assert.match(mockEstimateExplanation(a).explanation, /next 30 days is 0%/);
  a.predictions.adoption30d.pAdoptNext30 = 1.3;
  assert.equal(currentEstimateFacts(a).hasAdoption, false);
  const b = record(); b.status = "exited";
  assert.deepEqual(currentEstimateFacts(b), {hasAdoption: false, hasStay: false});
  const c = record(); c.daysInShelter = 75;
  assert.deepEqual(currentEstimateFacts(c), {hasAdoption: false, hasStay: false});
});

test("a new animal or changed estimate invalidates the component key even on the same revision", () => {
  const a = record();
  const key = estimateSnapshotKey(a);
  a.id = "another"; assert.notEqual(estimateSnapshotKey(a), key);
  a.id = "example";
  a.predictions.remainingStay.exceedsPredictionWindow = true;
  a.predictions.remainingStay.lowerBoundDays = 30;
  assert.notEqual(estimateSnapshotKey(a), key);
});

test("ignore stale backend ranges, failed provenance or malformed text, allow either real source", () => {
  const a = record(), res = mockEstimateExplanation(a);
  assert.equal(readExplanation({...res, source:"llm"}, a).source, "llm");
  assert.equal(readExplanation(res, a).source, "template");
  assert.throws(() => readExplanation({...res, animalRevision: 11}, a), /changed/);
  assert.throws(() => readExplanation({...res, daysInShelter: 15}, a), /changed/);
  assert.throws(() => readExplanation({...res, source:"model"}, a), /could not be read/);
  assert.throws(() => readExplanation({...res, explanation: " "}, a), /could not be read/);
});

test("a legacy or demo animal without a GET revision still checks the as-of day", () => {
  const a = record(); delete a.revision;
  const r = mockEstimateExplanation(a);
  assert.equal(readExplanation(r, a).source, "template");
  assert.throws(() => readExplanation({...r, daysInShelter: a.daysInShelter + 1}, a), /changed/);
});
