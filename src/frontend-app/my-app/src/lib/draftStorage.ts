// src/lib/draftStorage.ts
// Read / write / delete the intake draft (localStorage)
//
// Why not reuse usePersistentState:
//   that hook saves on every change, but this page has an explicit Save Draft button
//   and shows "unsaved changes"; with auto-save there would never be unsaved changes,
//   so these are three plain functions the page calls when a button is clicked

import type { IntakeDraft } from "@/types/intake";
import { createEmptyDraft } from "@/lib/intake";

const STORAGE_KEY = "furcast:intake-draft:v2";

export function loadDraft(): IntakeDraft | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    // Merge with an empty draft so drafts saved by older versions still load after new fields are added
    return { ...createEmptyDraft(), ...(JSON.parse(raw) as Partial<IntakeDraft>) };
  } catch {
    return null; // corrupted data: treat as no draft
  }
}

// Returns null on success, or an error message (usually: browser storage is full)
export function saveDraft(draft: IntakeDraft): string | null {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(draft));
    return null;
  } catch (err) {
    if (err instanceof DOMException && err.name === "QuotaExceededError") {
      return "Could not save the draft: browser storage is full.";
    }
    return "Could not save draft.";
  }
}

export function clearDraft(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}
