// src/api/validation.ts
// Request validation from contract §7.3 / §7.5, shared by the intake form and the mock BFF.
// Returns dotted field paths (same format as the BFF's 422 `fields`).

import type { AnimalCreate, AnimalUpdate, IntakeRecord } from "@/api/types";
import { parseIsoDate, todayInChicago } from "@/lib/chicagoDate";

export const SPECIES = ["Dog", "Cat"] as const;
export const SEX_AT_INTAKE = ["Female", "Male", "Unknown"] as const;
export const MAX_TEXT = 100;

const INTAKE_KEYS: (keyof IntakeRecord)[] = [
  "species",
  "intake_type",
  "intake_condition",
  "sex_at_intake",
  "breed_at_intake",
  "color_at_intake",
  "age_days_approx",
];
const TEXT_KEYS = ["intake_type", "intake_condition", "breed_at_intake", "color_at_intake"] as const;

function validDate(value: unknown): value is string {
  return typeof value === "string" && parseIsoDate(value) !== null;
}

function notInFuture(value: string, today: string): boolean {
  return (parseIsoDate(value) as number) <= (parseIsoDate(today) as number);
}

// Validates the intake fields present in `intake` (all required when `partial` is false)
function validateIntake(intake: unknown, partial: boolean, out: string[]) {
  if (typeof intake !== "object" || intake === null) {
    out.push("intake");
    return;
  }
  const rec = intake as Record<string, unknown>;
  for (const key of Object.keys(rec)) {
    if (!INTAKE_KEYS.includes(key as keyof IntakeRecord)) out.push(`intake.${key}`);
  }
  const has = (k: string) => Object.prototype.hasOwnProperty.call(rec, k);
  if (!partial) for (const k of INTAKE_KEYS) if (!has(k)) out.push(`intake.${k}`);

  if (has("species") && !SPECIES.includes(rec.species as never)) out.push("intake.species");
  if (has("sex_at_intake") && rec.sex_at_intake !== null && !SEX_AT_INTAKE.includes(rec.sex_at_intake as never)) {
    out.push("intake.sex_at_intake");
  }
  for (const k of TEXT_KEYS) {
    if (!has(k) || rec[k] === null) continue;
    if (typeof rec[k] !== "string" || (rec[k] as string).length > MAX_TEXT) out.push(`intake.${k}`);
  }
  if (has("age_days_approx") && rec.age_days_approx !== null) {
    const age = rec.age_days_approx;
    if (typeof age !== "number" || !Number.isFinite(age) || age < 0) out.push("intake.age_days_approx");
  }
}

function validName(name: unknown): boolean {
  return typeof name === "string" && name.trim().length > 0 && name.length <= MAX_TEXT;
}

export function validateAnimalCreate(body: AnimalCreate, today = todayInChicago()): string[] {
  const out: string[] = [];
  const allowed = ["name", "intake_date", "intake", "profile"];
  for (const key of Object.keys(body)) if (!allowed.includes(key)) out.push(key);
  if (!validName(body.name)) out.push("name");
  if (!validDate(body.intake_date) || !notInFuture(body.intake_date, today)) out.push("intake_date");
  validateIntake(body.intake, false, out);
  return [...new Set(out)];
}

// `current` supplies intake_date / status for cross-field checks
export function validateAnimalUpdate(
  body: AnimalUpdate,
  current: { intake_date: string },
  today = todayInChicago()
): string[] {
  const out: string[] = [];
  const allowed = ["name", "intake_date", "intake", "cover_photo_id", "profile", "status", "exit_date"];
  const keys = Object.keys(body);
  if (keys.length === 0) out.push("body");
  for (const key of keys) if (!allowed.includes(key)) out.push(key);
  if ("name" in body && !validName(body.name)) out.push("name");
  if ("intake_date" in body && (!validDate(body.intake_date) || !notInFuture(body.intake_date!, today))) {
    out.push("intake_date");
  }
  if ("intake" in body) validateIntake(body.intake, true, out);
  if ("status" in body && body.status !== "exited") out.push("status");
  if (body.status === "exited" && !("exit_date" in body)) out.push("exit_date");
  if ("exit_date" in body) {
    const intake = body.intake_date ?? current.intake_date;
    if (
      !validDate(body.exit_date) ||
      !notInFuture(body.exit_date!, today) ||
      (parseIsoDate(body.exit_date!) as number) < (parseIsoDate(intake) as number)
    ) {
      out.push("exit_date");
    }
  }
  return [...new Set(out)];
}

// Contract §4.2: trim strings; empty string → null
export function normalizeIntake<T extends Partial<IntakeRecord>>(intake: T): T {
  const result = { ...intake };
  for (const k of TEXT_KEYS) {
    const v = result[k];
    if (typeof v === "string") (result as Record<string, unknown>)[k] = v.trim() === "" ? null : v.trim();
  }
  return result;
}
