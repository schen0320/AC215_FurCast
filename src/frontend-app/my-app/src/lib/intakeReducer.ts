// src/lib/intakeReducer.ts
// New Intake page state machine. Pure: no API calls here.

import type { CompletedStep, IntakeDraft, IntakeRecordForm, ProfileDetails } from "@/types/intake";
import { createEmptyDraft } from "@/lib/intake";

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
  | { type: "record/update"; patch: Partial<IntakeRecordForm> }
  | { type: "profile/update"; patch: Partial<ProfileDetails> }
  | { type: "description/set"; text: string; fromTemplate: boolean }
  | { type: "step/complete"; step: number; collapse?: boolean }
  | { type: "registered"; animalId: string }
  | { type: "draft/reset" }
  | { type: "step/toggle"; step: number }
  | { type: "step/open"; step: number };

export function intakeReducer(state: IntakeState, action: IntakeAction): IntakeState {
  const withDraft = (patch: Partial<IntakeDraft>): IntakeState => ({
    ...state,
    draft: { ...state.draft, ...patch, updatedAt: new Date().toISOString() },
  });
  const { draft } = state;
  const registered = draft.registeredAnimalId !== null;

  switch (action.type) {
    case "record/update":
      if (registered) return state; // registered records are edited on the animal page
      return withDraft({ record: { ...draft.record, ...action.patch } });

    case "profile/update":
      if (registered) return state;
      return withDraft({ profile: { ...draft.profile, ...action.patch } });

    case "description/set":
      if (registered) return state;
      return withDraft({
        description: action.text,
        templateDescription: action.fromTemplate ? action.text : draft.templateDescription,
      });

    case "step/complete": {
      const completedStep = Math.min(4, Math.max(draft.completedStep, action.step)) as CompletedStep;
      const next = action.step + 1;
      const expandedSteps =
        action.collapse === false ? [...state.expandedSteps] : state.expandedSteps.filter((s) => s !== action.step);
      if (next <= 5 && !expandedSteps.includes(next)) expandedSteps.push(next);
      return { ...withDraft({ completedStep }), expandedSteps };
    }

    case "registered":
      return { draft: { ...draft, registeredAnimalId: action.animalId, completedStep: 4, updatedAt: new Date().toISOString() }, expandedSteps: [4, 5] };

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
