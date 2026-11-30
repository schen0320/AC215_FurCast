// src/pages/NewIntakePage.tsx — /intake/new
// On first load, continue a saved draft if there is one, otherwise start a new one.
// Mock mode: the mock BFF lives in page memory and starts empty on every page load, so a saved
// draft's intake (and its photos) can no longer exist there. Drop them up front and say why,
// instead of failing later with "intake not found" on publish.

import { useState } from "react";
import IntakeEditor from "@/components/intake/IntakeEditor";
import { createInitialState, createStateFromDraft } from "@/lib/intakeReducer";
import { loadDraft } from "@/lib/draftStorage";
import { USE_MOCK } from "@/config/env";

const STALE_PHOTOS_NOTICE =
  "Your saved draft was restored. Mock data resets when the page reloads, so its photos are gone: add them again in step 1. Your other details are kept.";

export default function NewIntakePage() {
  const [start] = useState(() => {
    const saved = loadDraft();
    if (!saved || saved.editingAnimalId) return { state: createInitialState(), notice: undefined };
    if (USE_MOCK && saved.intakeId) {
      const draft = { ...saved, intakeId: null, photos: [], coverPhotoId: null, aiSuggestedCoverId: null };
      return { state: { ...createStateFromDraft(draft), expandedSteps: [1] }, notice: STALE_PHOTOS_NOTICE };
    }
    return { state: createStateFromDraft(saved), notice: undefined };
  });
  return <IntakeEditor mode="new" initialState={start.state} notice={start.notice} />;
}
