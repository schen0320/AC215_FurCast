// src/lib/chicagoDate.ts
// Calendar dates in the shelter timezone (America/Chicago, same as the Austin training data).
// Contract §4.1: days_in_shelter = (today in America/Chicago − intake_date) in whole days.

export const SHELTER_TIME_ZONE = "America/Chicago";

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

// Today's calendar date in America/Chicago as "YYYY-MM-DD" (en-CA formats as ISO)
export function todayInChicago(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: SHELTER_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

// Strictly parse "YYYY-MM-DD" into a UTC day number; null if not a real calendar date
export function parseIsoDate(value: string): number | null {
  const m = ISO_DATE.exec(value);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const ms = Date.UTC(y, mo - 1, d);
  const check = new Date(ms);
  if (check.getUTCFullYear() !== y || check.getUTCMonth() !== mo - 1 || check.getUTCDate() !== d) {
    return null;
  }
  return ms / 86_400_000;
}

// Whole calendar days from `from` to `to` (both "YYYY-MM-DD")
export function daysBetween(from: string, to: string): number {
  const a = parseIsoDate(from);
  const b = parseIsoDate(to);
  if (a === null || b === null) throw new Error(`Invalid date: ${a === null ? from : to}`);
  return b - a;
}

export function addDays(date: string, days: number): string {
  const n = parseIsoDate(date);
  if (n === null) throw new Error(`Invalid date: ${date}`);
  return new Date((n + days) * 86_400_000).toISOString().slice(0, 10);
}

// intake_month for PredictionInput: month of the intake calendar date
export function monthOf(date: string): number {
  if (parseIsoDate(date) === null) throw new Error(`Invalid date: ${date}`);
  return Number(date.slice(5, 7));
}
