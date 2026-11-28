// src/pages/NewIntakePage.tsx
// New Intake: 1 intake record (model inputs) → 2 profile → 3 description → 4 review & register
// (POST /animals) → 5 photos (POST /animals/{id}/photos). Draft saved in localStorage until registered.

import { useEffect, useReducer, useState } from "react";
import { useBlocker, useNavigate } from "react-router";
import { api, ApiError } from "@/api";
import type { Animal } from "@/api/types";
import StepSection from "@/components/intake/StepSection";
import IntakeFooter from "@/components/intake/IntakeFooter";
import ProfileSummary from "@/components/intake/ProfileSummary";
import UnsavedChangesDialog from "@/components/intake/UnsavedChangesDialog";
import IntakeRecordStep from "@/components/intake/steps/IntakeRecordStep";
import ProfileDetailsStep from "@/components/intake/steps/ProfileDetailsStep";
import DescriptionDraftStep from "@/components/intake/steps/DescriptionDraftStep";
import ReviewRegisterStep from "@/components/intake/steps/ReviewRegisterStep";
import PhotosStep from "@/components/intake/steps/PhotosStep";
import { INTAKE_STEPS, draftToAnimalCreate, getStepStatus } from "@/lib/intake";
import { createInitialState, createStateFromDraft, intakeReducer } from "@/lib/intakeReducer";
import { clearDraft, loadDraft, saveDraft } from "@/lib/draftStorage";
import { appendAction } from "@/lib/staffNotes";
import type { IntakeDraft } from "@/types/intake";

function initState() {
  const saved = loadDraft();
  return saved && saved.registeredAnimalId === null ? createStateFromDraft(saved) : createInitialState();
}

const isBlank = (d: IntakeDraft) => d.completedStep === 0 && !d.record.name.trim() && !d.record.species;

export default function NewIntakePage() {
  const [state, dispatch] = useReducer(intakeReducer, undefined, initState);
  const { draft, expandedSteps } = state;
  const navigate = useNavigate();

  const [savedVersion, setSavedVersion] = useState<string | null>(() => (isBlank(draft) ? null : draft.updatedAt));
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(savedVersion);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [registered, setRegistered] = useState<Animal | null>(null);

  const isRegistered = draft.registeredAnimalId !== null;
  const hasUnsavedChanges = !isRegistered && !isBlank(draft) && draft.updatedAt !== savedVersion;

  function handleSaveDraft(): boolean {
    const error = saveDraft(draft);
    setSaveError(error);
    if (error) return false;
    setSavedVersion(draft.updatedAt);
    setLastSavedAt(new Date().toISOString());
    return true;
  }

  function resetAll() {
    clearDraft();
    dispatch({ type: "draft/reset" });
    setRegistered(null);
    setSavedVersion(null);
    setLastSavedAt(null);
    setSaveError(null);
  }

  function handleDiscard() {
    if (!window.confirm("Discard this draft?")) return;
    resetAll();
  }

  // POST /animals; returns an error message or null
  async function handleRegister(): Promise<string | null> {
    try {
      const animal = await api.createAnimal(draftToAnimalCreate(draft));
      clearDraft();
      appendAction(animal.animal_id, "Intake registered");
      setRegistered(animal);
      dispatch({ type: "registered", animalId: animal.animal_id });
      return null;
    } catch (err) {
      if (err instanceof ApiError && err.fields.length) return `${err.message}: ${err.fields.join(", ")}`;
      return err instanceof Error ? err.message : "Could not register the intake.";
    }
  }

  // Leave-page protection (refresh / close tab, and in-app navigation)
  useEffect(() => {
    if (!hasUnsavedChanges) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [hasUnsavedChanges]);

  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) => hasUnsavedChanges && currentLocation.pathname !== nextLocation.pathname
  );

  function handleEditStep(step: number) {
    dispatch({ type: "step/open", step });
    requestAnimationFrame(() => {
      document.getElementById(`intake-step-${step}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  function renderStepContent(step: number) {
    switch (step) {
      case 1:
        return <IntakeRecordStep draft={draft} dispatch={dispatch} />;
      case 2:
        return <ProfileDetailsStep draft={draft} dispatch={dispatch} />;
      case 3:
        return <DescriptionDraftStep draft={draft} dispatch={dispatch} />;
      case 4:
        return <ReviewRegisterStep draft={draft} registered={registered} onEditStep={handleEditStep} onRegister={handleRegister} />;
      case 5:
        return draft.registeredAnimalId ? (
          <PhotosStep
            animalId={draft.registeredAnimalId}
            name={draft.record.name.trim()}
            onOpenAnimal={() => navigate(`/animals/${draft.registeredAnimalId}`)}
            onStartNew={resetAll}
          />
        ) : null;
    }
  }

  // Step 5 unlocks only after registration (completedStep 4 + registeredAnimalId)
  const stepStatus = (step: number) =>
    step === 5 && !isRegistered ? "locked" : getStepStatus(step, draft.completedStep);

  return (
    <main className="flex flex-1 flex-col overflow-hidden bg-slate-50">
      <header className="shrink-0 border-b border-slate-200 bg-white px-10 py-5">
        <h1 className="text-2xl font-bold text-slate-900">New Intake</h1>
      </header>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-6xl items-start gap-6 px-10 py-8">
          <div className="flex min-w-0 flex-1 flex-col gap-5">
            {INTAKE_STEPS.map(({ step, title }) => (
              <StepSection
                key={step}
                step={step}
                title={title}
                status={stepStatus(step)}
                expanded={expandedSteps.includes(step)}
                onToggle={() => dispatch({ type: "step/toggle", step })}
              >
                {renderStepContent(step)}
              </StepSection>
            ))}
          </div>

          <aside className="sticky top-8 w-72 shrink-0">
            <ProfileSummary draft={draft} stepStatus={stepStatus} />
          </aside>
        </div>
      </div>

      {!isRegistered && (
        <IntakeFooter
          hasUnsavedChanges={hasUnsavedChanges}
          lastSavedAt={lastSavedAt}
          saveError={saveError}
          onSaveDraft={handleSaveDraft}
          onDiscard={handleDiscard}
        />
      )}

      {blocker.state === "blocked" && (
        <UnsavedChangesDialog
          onSaveAndLeave={() => {
            if (handleSaveDraft()) blocker.proceed();
            else blocker.reset();
          }}
          onLeave={() => blocker.proceed()}
          onStay={() => blocker.reset()}
        />
      )}
    </main>
  );
}
