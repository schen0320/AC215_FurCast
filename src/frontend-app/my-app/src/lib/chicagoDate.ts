// src/lib/chicagoDate.ts
// Calendar dates in the shelter timezone (America/Chicago — the Austin training-data timezone).
// The BFF computes days_in_shelter / intake_month this way (contract §6.1); the frontend uses
// it for date pickers ("not in the future") and in the mock BFF.

export const SHELTER_TIME_ZONE = "America/Chicago";

export function todayInChicago(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: SHELTER_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

// Strict "YYYY-MM-DD" → UTC day number, or null if not a real date
export function dayNumber(date: string): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const ms = Date.UTC(y, mo - 1, d);
  const c = new Date(ms);
  if (c.getUTCFullYear() !== y || c.getUTCMonth() !== mo - 1 || c.getUTCDate() !== d) return null;
  return ms / 86_400_000;
}

export function daysBetween(from: string, to: string): number {
  const a = dayNumber(from);
  const b = dayNumber(to);
  if (a === null || b === null) throw new Error(`Invalid date: ${a === null ? from : to}`);
  return b - a;
}

export function addDays(date: string, days: number): string {
  const n = dayNumber(date);
  if (n === null) throw new Error(`Invalid date: ${date}`);
  return new Date((n + days) * 86_400_000).toISOString().slice(0, 10);
}

export function monthOf(date: string): number {
  return Number(date.slice(5, 7));
}

// Monday of the current week (America/Chicago), for "this week" counts
export function mondayOf(date: string): string {
  const n = dayNumber(date);
  if (n === null) throw new Error(`Invalid date: ${date}`);
  const weekday = new Date(n * 86_400_000).getUTCDay(); // 0 = Sunday
  return addDays(date, -((weekday + 6) % 7));
}
