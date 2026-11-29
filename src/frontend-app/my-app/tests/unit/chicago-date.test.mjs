import assert from "node:assert/strict";
import test from "node:test";
import { dayNumber, daysBetween, mondayOf, todayInChicago } from "../../src/lib/chicagoDate.ts";

test("the intake date rolls over at Chicago midnight, even in summer", () => {
  assert.equal(todayInChicago(new Date("2026-07-01T04:59:59Z")), "2026-06-30");
  assert.equal(todayInChicago(new Date("2026-07-01T05:00:00Z")), "2026-07-01");
});

test("malformed and impossible dates are rejected", () => {
  assert.equal(dayNumber("2026-02-29"), null);
  assert.equal(dayNumber("2026-2-01"), null);
  assert.throws(() => daysBetween("2026-02-29", "2026-03-01"), /Invalid date/);
  assert.notEqual(dayNumber("2024-02-29"), null);
});

test("shelter days and Monday are computed by calendar date across DST", () => {
  assert.equal(daysBetween("2026-03-07", "2026-03-09"), 2);
  assert.equal(daysBetween("2026-10-02", "2026-10-01"), -1);
  assert.equal(mondayOf("2026-03-08"), "2026-03-02");
  assert.equal(mondayOf("2026-03-09"), "2026-03-09");
});
