// src/pages/NewIntakePage.tsx — /intake/new
// On first load, continue a saved draft if there is one, otherwise start a new one.

import { useState } from "react";
import IntakeEditor from "@/components/intake/IntakeEditor";
import { createInitialState, createStateFromDraft } from "@/lib/intakeReducer";
import { loadDraft } from "@/lib/draftStorage";

export default function NewIntakePage() {
  const [initialState] = useState(() => {
    const saved = loadDraft();
    return saved && !saved.editingAnimalId ? createStateFromDraft(saved) : createInitialState();
  });
  return <IntakeEditor mode="new" initialState={initialState} />;
}
