// src/lib/intakeReducer.ts
// State machine of the New Intake page: every change to the draft goes through here
// The reducer is pure: no API calls, no mutation; it computes the next state from its inputs

import { stillMatches, type DescriptionSnapshot, type GeneratedDescription } from "@/lib/descriptionDraft";
import type { EstimateResponse, PhotoScore } from "@/types/api";
import type { CompletedStep, IntakeAttributes, IntakeDraft, IntakePhoto, ProfileDetails } from "@/types/intake";
import { createEmptyDraft } from "@/lib/intake";
import { ageDaysFromValue, ageGroupFromDays, highestScoringPhoto, modelBreed } from "@/lib/rules";

// Highest-scoring rated photo (cover suggestion rule)
export const bestPhotoId = (photos: IntakePhoto[]) =>
  highestScoringPhoto(photos.map((p) => ({ id: p.id, score: p.rating?.status === "ok" ? p.rating.displayScore : null })));

export interface IntakeState {
  draft: IntakeDraft;
  expandedSteps: number[];
}

export function createInitialState(): IntakeState {
  return { draft: createEmptyDraft(), expandedSteps: [1] };
}

export function createStateFromDraft(draft: IntakeDraft): IntakeState {
  return { draft, expandedSteps: [Math.min(draft.completedStep + 1, 5)] };
}

export type IntakeAction =
  | { type: "intake/set"; intakeId: string | null }
  | { type: "photos/add"; photos: IntakePhoto[] }
  | { type: "photos/remove"; id: string }
  | { type: "photos/clear" }
  | { type: "photos/setCover"; id: string }
  | { type: "photos/applyRatings"; ratings: Record<string, PhotoScore> }
  | { type: "estimate/set"; estimate: EstimateResponse }
  | { type: "attributes/update"; patch: Partial<IntakeAttributes> }
  | { type: "profile/update"; patch: Partial<ProfileDetails> }
  | { type: "description/set"; text: string }
  | { type: "description/generated"; result: GeneratedDescription; snapshot: DescriptionSnapshot; openNext?: boolean }
  | { type: "step/complete"; step: number; collapse?: boolean }
  | { type: "published"; animalId: string }
  | { type: "draft/reset" }
  | { type: "step/toggle"; step: number }
  | { type: "step/open"; step: number };

// Attributes pre-filled from the estimate (rules), all editable by staff.
// Species and breed come from the breed model's most likely class.
function attributesFromEstimate(e: EstimateResponse, previous: IntakeAttributes | null): IntakeAttributes {
  const prefill = modelBreed(e);
  return {
    species: e.speciesFromBreed.value === "Dog" || e.speciesFromBreed.value === "Cat" ? e.speciesFromBreed.value : previous?.species ?? null,
    speciesSource: "rule",
    breedAtIntake: prefill ?? previous?.breedAtIntake ?? "",
    breedSource: prefill ? "rule" : previous?.breedSource ?? null,
    isMixed: previous?.isMixed ?? false,
    ageValue: previous?.ageValue ?? "",
    ageUnit: previous?.ageUnit ?? "years",
    ageGroup: previous?.ageGroup ?? "",
    ageGroupSource: previous?.ageGroupSource ?? null,
    colorAtIntake: previous?.colorAtIntake ?? "",
  };
}

export function intakeReducer(state: IntakeState, action: IntakeAction): IntakeState {
  const withDraft = (patch: Partial<IntakeDraft>): IntakeState => ({
    ...state,
    draft: { ...state.draft, ...patch, updatedAt: new Date().toISOString() },
  });
  const { draft } = state;

  switch (action.type) {
    case "intake/set":
      return { ...state, draft: { ...draft, intakeId: action.intakeId } };

    // ===== Photos =====
    case "photos/add": {
      const photos = [...draft.photos, ...action.photos];
      return withDraft({
        photos,
        coverPhotoId: draft.coverPhotoId ?? action.photos[0]?.id ?? null,
        // Editing an existing animal: uploads arrive already scored, so update the suggestion now
        ...(draft.editingAnimalId ? { aiSuggestedCoverId: bestPhotoId(photos) } : {}),
      });
    }

    case "photos/remove": {
      const photos = draft.photos.filter((p) => p.id !== action.id);
      const coverPhotoId = draft.coverPhotoId === action.id ? (photos[0]?.id ?? null) : draft.coverPhotoId;
      // The suggested photo was removed: suggest the best remaining one
      const aiSuggestedCoverId = draft.aiSuggestedCoverId === action.id ? bestPhotoId(photos) : draft.aiSuggestedCoverId;
      return withDraft({ photos, coverPhotoId, aiSuggestedCoverId });
    }

    case "photos/clear":
      // the BFF no longer has this draft's photos (e.g. mock data reset)
      return withDraft({ intakeId: null, photos: [], coverPhotoId: null, aiSuggestedCoverId: null });

    case "photos/setCover":
      return withDraft({ coverPhotoId: action.id });

    case "photos/applyRatings": {
      // Fill in scores and sort by score, highest first (unrated last)
      const photos = draft.photos
        .map((p) => ({ ...p, rating: action.ratings[p.id] ?? p.rating }))
        .sort((a, b) => (b.rating?.displayScore ?? -1) - (a.rating?.displayScore ?? -1));
      // The server compares only the photos in this request (often just the new upload), so pick
      // the suggestion across all rated photos. Move the cover only when the suggestion changes,
      // so a cover staff chose is kept when a lower-scoring photo is added.
      const best = bestPhotoId(photos);
      return withDraft({
        photos,
        coverPhotoId: best && best !== draft.aiSuggestedCoverId ? best : draft.coverPhotoId,
        aiSuggestedCoverId: best,
      });
    }

    // ===== Breed model + rules =====
    case "estimate/set":
      return withDraft({ estimate: action.estimate, attributes: attributesFromEstimate(action.estimate, draft.attributes) });

    case "attributes/update": {
      const base: IntakeAttributes = draft.attributes ?? {
        species: null, speciesSource: "staff", breedAtIntake: "", breedSource: null,
        isMixed: false, ageValue: "", ageUnit: "years", ageGroup: "", ageGroupSource: null, colorAtIntake: "",
      };
      const patch = { ...action.patch };
      if ("species" in patch) patch.speciesSource = "staff";
      if ("breedAtIntake" in patch) patch.breedSource = "staff";
      if ("ageGroup" in patch) patch.ageGroupSource = patch.ageGroup ? "staff" : null;
      const next: IntakeAttributes = { ...base, ...patch };
      // Until staff pick an age group themselves, keep it in sync with the entered age (rule age_group_v1)
      if (!("ageGroup" in patch) && next.ageGroupSource !== "staff" && ("ageValue" in patch || "ageUnit" in patch || "species" in patch)) {
        const days = ageDaysFromValue(next.ageValue, next.ageUnit);
        const group = days === null || Number.isNaN(days) ? null : ageGroupFromDays(days, next.species);
        next.ageGroup = group ?? "";
        next.ageGroupSource = group ? "rule" : null;
      }
      return withDraft({ attributes: next });
    }

    // ===== Profile / description =====
    case "profile/update":
      return withDraft({ profile: { ...draft.profile, ...action.patch } });

    case "description/set":
      return withDraft({ description: action.text });
    case "description/generated": {
      if (!stillMatches(draft, action.snapshot)) return state;
      const next = withDraft({
        description: action.result.description, templateDescription: action.result.description,
        generatedDescriptionSource: action.result.source, descriptionProof: action.result.descriptionProof ?? null,
      });
      return action.openNext ? intakeReducer(next, { type: "step/complete", step: 3 }) : next;
    }

    // ===== Step flow =====
    case "step/complete": {
      const completedStep = Math.max(draft.completedStep, action.step) as CompletedStep;
      const next = action.step + 1;
      const expandedSteps =
        action.collapse === false ? [...state.expandedSteps] : state.expandedSteps.filter((s) => s !== action.step);
      if (next <= 5 && !expandedSteps.includes(next)) expandedSteps.push(next);
      return { ...withDraft({ completedStep }), expandedSteps };
    }

    case "published":
      return { ...withDraft({ completedStep: 5, publishedAnimalId: action.animalId }), expandedSteps: [5] };

    case "draft/reset":
      return createInitialState();

    case "step/open":
      if (action.step > draft.completedStep + 1) return state;
      if (state.expandedSteps.includes(action.step)) return state;
      return { ...state, expandedSteps: [...state.expandedSteps, action.step] };

    case "step/toggle": {
      if (action.step > draft.completedStep + 1) return state;
      const isOpen = state.expandedSteps.includes(action.step);
      return {
        ...state,
        expandedSteps: isOpen ? state.expandedSteps.filter((s) => s !== action.step) : [...state.expandedSteps, action.step],
      };
    }
  }
}
