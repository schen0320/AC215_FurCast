// src/lib/format.ts
// Small date and text formatting helpers

// "2026-09-26" → Date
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
  return parseDate(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

// ISO timestamp → "Nov 28, 2026, 2:05 PM CST" (shelter timezone)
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

// 730 → "730 days (≈ 2.0 yrs)"
export function formatAgeDays(days: number | null): string {
  if (days === null) return "Unknown";
  const years = days / 365;
  const approx = years >= 1 ? `${years.toFixed(1)} yrs` : `${(days / 30).toFixed(0)} mo`;
  return `${Math.round(days)} days (≈ ${approx})`;
}

// Short, readable label for an animal ID. The BFF uses 32-character hex IDs, which are hard to
// read aloud; show the first 6 characters in upper case ("3238073102fd…" → "323807"). The full ID
// is still used for every request and can be shown in a tooltip. Other IDs (mock data) are kept.
export function formatAnimalId(id: string): string {
  return /^[0-9a-f]{32}$/i.test(id) ? id.slice(0, 6).toUpperCase() : id;
}
