// src/lib/draftStorage.ts
// Read / write / delete the intake draft (localStorage)
//
// Why not reuse usePersistentState:
//   that hook saves on every change, but this page has an explicit Save Draft button
//   and shows "unsaved changes"; with auto-save there would never be unsaved changes,
//   so these are three plain functions the page calls when a button is clicked

import type { IntakeAttributes, IntakeDraft } from "@/types/intake";
import { createEmptyDraft } from "@/lib/intake";
import { ageValueFromDays } from "@/lib/rules";
import { DAYS_PER_MONTH, DAYS_PER_YEAR } from "@/config/rules";

import { USE_MOCK } from "@/config/env";
import { getSession } from "@/lib/session";

const STORAGE_KEY = "furcast:intake-draft:v2";

function draftStorage() {
  if (USE_MOCK) return { storage: localStorage, key: STORAGE_KEY };
  const staff = getSession()?.staff;
  const uid = staff?.uid;
  if (!uid) throw new Error("Staff session is unavailable.");
  const workspace = staff.workspaceId;
  const scope = !workspace || workspace === "legacy" || workspace === uid ? uid : `${uid}:${workspace}`;
  return { storage: sessionStorage, key: `${STORAGE_KEY}:${scope}` };
}

const DEFAULT_ATTRIBUTES: IntakeAttributes = {
  species: null,
  speciesSource: "staff",
  breedAtIntake: "",
  breedSource: null,
  isMixed: false,
  ageValue: "",
  ageUnit: "years",
  ageGroup: "",
  ageGroupSource: null,
  colorAtIntake: "",
};

// Bring a draft saved by an older version up to the current shape: fill missing fields
// (also inside `profile` and `attributes`) and convert the old years + months age fields.
function normalizeDraft(saved: Partial<IntakeDraft>): IntakeDraft {
  const empty = createEmptyDraft();
  let attributes: IntakeAttributes | null = null;
  if (saved.attributes) {
    const old = saved.attributes as Partial<IntakeAttributes> & { ageYears?: string; ageMonths?: string };
    attributes = { ...DEFAULT_ATTRIBUTES, ...old };
    if (old.ageValue === undefined && (old.ageYears || old.ageMonths)) {
      const days = Math.round(Number(old.ageYears || 0) * DAYS_PER_YEAR + Number(old.ageMonths || 0) * DAYS_PER_MONTH);
      const converted = Number.isFinite(days) && days >= 0 ? ageValueFromDays(days) : { value: "", unit: "years" as const };
      attributes.ageValue = converted.value;
      attributes.ageUnit = converted.unit;
    }
    delete (attributes as { ageYears?: string }).ageYears;
    delete (attributes as { ageMonths?: string }).ageMonths;
  }
  return {
    ...empty,
    ...saved,
    profile: { ...empty.profile, ...(saved.profile ?? {}) },
    attributes,
  };
}

export function loadDraft(): IntakeDraft | null {
  try {
    const { storage, key } = draftStorage();
    const raw = storage.getItem(key);
    if (!raw) return null;
    return normalizeDraft(JSON.parse(raw) as Partial<IntakeDraft>);
  } catch {
    return null; // corrupted data: treat as no draft
  }
}

// Returns null on success, or an error message (usually: browser storage is full)
export function saveDraft(draft: IntakeDraft): string | null {
  try {
    const { storage, key } = draftStorage();
    storage.setItem(key, JSON.stringify(draft));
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
    const { storage, key } = draftStorage();
    storage.removeItem(key);
  } catch {
    // ignore
  }
}
