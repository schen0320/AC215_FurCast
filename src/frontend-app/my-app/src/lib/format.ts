// src/lib/format.ts
// Date formatting helpers for "YYYY-MM-DD" calendar dates and ISO timestamps.

function parseDate(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

// "2026-09-26" → "Saturday, Sep 26 2026"
export function formatLongDate(iso: string): string {
  const date = parseDate(iso);
  const weekday = date.toLocaleDateString("en-US", { weekday: "long" });
  const monthDay = date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  return `${weekday}, ${monthDay} ${date.getFullYear()}`;
}

// "2026-09-22" → "Sep 22, 2026"
export function formatShortDate(iso: string): string {
  return parseDate(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

// ISO timestamp → "Nov 28, 2026, 2:05 PM" in the shelter timezone
export function formatTimestamp(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    timeZone: "America/Chicago",
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

// 730 → "730 days (≈ 2.0 years)"
export function formatAgeDays(days: number | null): string {
  if (days === null) return "Unknown";
  const years = days / 365.25;
  const approx = years >= 1 ? `${years.toFixed(1)} years` : `${(days / 30.44).toFixed(1)} months`;
  return `${Math.round(days)} days (≈ ${approx})`;
}
