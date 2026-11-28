// src/lib/staffNotes.ts
// Prototype-only staff features kept from the original dashboard: "How we can help"
// suggestions and the action history. They are NOT part of the BFF contract yet
// (contract §4.4 / T6), so they live in this browser's localStorage only.

export type SuggestionStatus = "open" | "done" | "dismissed";

export interface Suggestion {
  id: string;
  message: string;
  status: SuggestionStatus;
}

export interface ActionLog {
  id: string;
  description: string;
  staff: string;
  at: string; // ISO timestamp
}

export interface StaffNotes {
  suggestions: Suggestion[];
  history: ActionLog[];
}

export const CURRENT_STAFF = "Jessica Martinez"; // prototype persona (sidebar user)
export const EMPTY_NOTES: StaffNotes = { suggestions: [], history: [] };

export const notesKey = (animalId: string) => `furcast:staff-notes:v1:${animalId}`;

export function newId(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
}

export function logAction(notes: StaffNotes, description: string): StaffNotes {
  const entry: ActionLog = { id: newId("a"), description, staff: CURRENT_STAFF, at: new Date().toISOString() };
  return { ...notes, history: [entry, ...notes.history].slice(0, 50) };
}

// Append an action to an animal's notes outside React (e.g. right after intake registration)
export function appendAction(animalId: string, description: string): void {
  try {
    const raw = localStorage.getItem(notesKey(animalId));
    const notes = raw ? (JSON.parse(raw) as StaffNotes) : EMPTY_NOTES;
    localStorage.setItem(notesKey(animalId), JSON.stringify(logAction(notes, description)));
  } catch {
    // storage unavailable: the log is a convenience only
  }
}
