// src/components/intake/IntakeEditor.tsx
// The 5-step intake flow, used for both:
//   mode "new"  — New Intake: draft saved in localStorage, Publish → POST /intakes/{id}/publish
//   mode "edit" — Edit profile of an existing animal: prefilled from GET /animals/{id},
//                 "Save changes" → PATCH /animals/{id} with only the changed fields
// Layout: header | 5 step cards on the left + Profile Summary on the right | fixed footer (new mode)

import { useEffect, useReducer, useRef, useState } from "react";
import { Link, useBlocker, useNavigate } from "react-router";
import { ArrowLeft } from "lucide-react";
import StepSection from "@/components/intake/StepSection";
import IntakeFooter from "@/components/intake/IntakeFooter";
import ProfileSummary from "@/components/intake/ProfileSummary";
import UnsavedChangesDialog from "@/components/intake/UnsavedChangesDialog";
import UploadPhotosStep from "@/components/intake/steps/UploadPhotosStep";
import AttributeEstimatesStep from "@/components/intake/steps/AttributeEstimatesStep";
import ProfileDetailsStep from "@/components/intake/steps/ProfileDetailsStep";
import DescriptionDraftStep from "@/components/intake/steps/DescriptionDraftStep";
import ReviewPublishStep from "@/components/intake/steps/ReviewPublishStep";
import SourceBadge from "@/components/common/SourceBadge";
import { INTAKE_STEPS, getStepStatus } from "@/lib/intake";
import { intakeReducer, type IntakeState } from "@/lib/intakeReducer";
import { clearDraft, saveDraft } from "@/lib/draftStorage";
import { draftToAnimalUpdate } from "@/lib/editAnimal";
import { publish } from "@/services/intakeAi";
import { ApiError, createIntake, saveSharedDraft, updateAnimal } from "@/services/api";
import type { Animal } from "@/types/api";
import type { IntakeDraft } from "@/types/intake";

type IntakeEditorProps =
  | { mode: "new"; initialState: IntakeState; notice?: string; sharedVersion?: number }
  | { mode: "edit"; initialState: IntakeState; animal: Animal };

// An untouched draft does not count as unsaved changes
const isBlank = (d: IntakeDraft) => d.photos.length === 0 && d.completedStep === 0;

function errorText(err: unknown, fallback: string): string {
  if (err instanceof ApiError && err.fields.length) return `${err.message} (${err.fields.join(", ")})`;
  return err instanceof Error ? err.message : fallback;
}

export default function IntakeEditor(props: IntakeEditorProps) {
  const isEdit = props.mode === "edit";
  const animal = isEdit ? props.animal : null;
  const [state, dispatch] = useReducer(intakeReducer, props.initialState);
  const [initialDraft] = useState(props.initialState.draft);
  const { draft, expandedSteps } = state;
  const [sharedVersion, setSharedVersion] = useState(props.mode === "new" ? props.sharedVersion : undefined);
  const [savingDraft, setSavingDraft] = useState(false);
  const [animalRevision, setAnimalRevision] = useState(animal?.revision);
  // Edit mode: the cover as saved on the server (changes when a photo is removed)
  const [serverCoverId, setServerCoverId] = useState(animal?.coverPhotoId ?? null);
  const navigate = useNavigate();
  const discarding = useRef(false);

  // ================= Save state (new mode: local draft) =================
  // Instead of an "unsaved" flag, remember the draft's updatedAt at the last save:
  // if the current updatedAt differs, the draft changed after saving → unsaved changes
  const [savedVersion, setSavedVersion] = useState<string | null>(() => (isBlank(draft) ? null : draft.updatedAt));
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(savedVersion);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedEdit, setSavedEdit] = useState(false);

  // Edit mode: unsaved = the PATCH body would not be empty
  const pendingUpdate = animal ? draftToAnimalUpdate({ ...animal, coverPhotoId: serverCoverId }, initialDraft, draft) : null;
  const isPublished = draft.completedStep === 5;
  const hasUnsavedChanges = isEdit
    ? !savedEdit && Object.keys(pendingUpdate ?? {}).length > 0
    : !isPublished && !isBlank(draft) && draft.updatedAt !== savedVersion;

  // Returns whether saving succeeded
  async function handleSaveDraft(): Promise<boolean> {
    if (sharedVersion !== undefined) {
      setSavingDraft(true);
      setSaveError(null);
      try {
        const intakeId = draft.intakeId ?? (await createIntake()).intakeId;
        if (!draft.intakeId) dispatch({ type: "intake/set", intakeId });
        const { profile, attributes, description, templateDescription, generatedDescriptionSource, descriptionProof, completedStep, coverPhotoId } = draft;
        const saved = await saveSharedDraft(intakeId, sharedVersion, {
          profile, attributes, description, templateDescription, generatedDescriptionSource, descriptionProof, completedStep, coverPhotoId,
        });
        setSharedVersion(saved.version);
        setSavedVersion(draft.updatedAt);
        setLastSavedAt(new Date().toISOString());
        return true;
      } catch (err) {
        setSaveError(errorText(err, "Could not save the shared draft."));
        return false;
      } finally {
        setSavingDraft(false);
      }
    }
    const error = saveDraft(draft);
    setSaveError(error);
    if (error) return false;
    setSavedVersion(draft.updatedAt);
    setLastSavedAt(new Date().toISOString());
    return true;
  }

  function handleDiscard() {
    if (sharedVersion !== undefined) {
      if (window.confirm("Leave this draft and discard your unsaved changes? Saved details stay available to the team.")) {
        discarding.current = true;
        navigate("/workspace");
      }
      return;
    }
    if (!window.confirm("Discard this draft? Photos and details will be removed.")) return;
    clearDraft();
    dispatch({ type: "draft/reset" });
    setSavedVersion(null);
    setLastSavedAt(null);
    setSaveError(null);
  }

  // Shown above the steps (e.g. a restored draft lost its photos); cleared when dismissed
  const [notice, setNotice] = useState<string | null>(props.mode === "new" ? (props.notice ?? null) : null);

  // ================= Publish (new) / Save changes (edit) =================
  const [publishedAnimal, setPublishedAnimal] = useState<Animal | null>(null);
  const backToDashboard = () => navigate(animal ? `/dashboard?animal=${encodeURIComponent(animal.id)}` : "/dashboard");

  async function saveEdit(): Promise<string | null> {
    if (!animal || !pendingUpdate) return null;
    if (Object.keys(pendingUpdate).length === 0) {
      backToDashboard();
      return null;
    }
    try {
      await updateAnimal(animal.id, pendingUpdate, animalRevision);
      setSavedEdit(true);
      return null;
    } catch (err) {
      return errorText(err, "Could not save the changes.");
    }
  }

  async function handlePublish(): Promise<string | null> {
    if (isEdit) return saveEdit();
    try {
      // POST /intakes/{id}/publish: the BFF creates the animal, calls the Austin models and returns it with predictions
      const created = await publish(draft, sharedVersion);
      setPublishedAnimal(created);
      // The draft is now a real profile: delete the saved draft and mark step 5 as done
      clearDraft();
      dispatch({ type: "published", animalId: created.id });
      setSaveError(null);
      return null;
    } catch (err) {
      // The server no longer has this intake (expired, or mock data reset on reload): keep what
      // staff typed, drop the photos and send them back to step 1 instead of a bare 404
      if (err instanceof ApiError && err.code === "INTAKE_NOT_FOUND") {
        dispatch({ type: "photos/clear" });
        setNotice("The server no longer has this draft's photos (mock data resets when the page reloads). Add the photos again in step 1, then publish. Your other details are kept.");
        handleEditStep(1);
        return null;
      }
      return errorText(err, "Could not publish.");
    }
  }

  function handleStartNew() {
    setPublishedAnimal(null);
    dispatch({ type: "draft/reset" });
    setSavedVersion(null);
    setLastSavedAt(null);
    setSaveError(null);
    if (sharedVersion !== undefined) setSharedVersion(0);
  }

  // ================= Leave-page protection =================

  // 1. Refresh / close tab: the browser's own prompt (its text cannot be customised)
  useEffect(() => {
    if (!hasUnsavedChanges) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = ""; // some older browsers need this to show the prompt
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [hasUnsavedChanges]);

  // 2. In-app navigation (sidebar etc.): useBlocker stops it and our dialog decides
  const blocker = useBlocker(({ currentLocation, nextLocation }) =>
    !discarding.current && hasUnsavedChanges && currentLocation.pathname !== nextLocation.pathname);

  // Edit mode: after a successful save, leave the page. Declared after useBlocker so the blocker
  // has already seen "no unsaved changes" when this navigation happens.
  useEffect(() => {
    if (savedEdit) backToDashboard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [savedEdit]);

  // ================= Edit buttons in Review =================
  function handleEditStep(step: number) {
    dispatch({ type: "step/open", step });
    // Wait until React has rendered the expanded card, then scroll to it
    requestAnimationFrame(() => {
      document.getElementById(`intake-step-${step}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  function renderStepContent(step: number) {
    switch (step) {
      case 1:
        return (
          <UploadPhotosStep
            draft={draft}
            dispatch={dispatch}
            animalRevision={animalRevision}
            onAnimalRevision={setAnimalRevision}
            onAnimalCover={setServerCoverId}
          />
        );
      case 2:
        return <AttributeEstimatesStep draft={draft} dispatch={dispatch} />;
      case 3:
        return <ProfileDetailsStep draft={draft} dispatch={dispatch} />;
      case 4:
        return <DescriptionDraftStep draft={draft} dispatch={dispatch} />;
      case 5:
        return (
          <ReviewPublishStep
            draft={draft}
            published={publishedAnimal}
            hasChanges={isEdit ? Object.keys(pendingUpdate ?? {}).length > 0 : true}
            onEditStep={handleEditStep}
            onPublish={handlePublish}
            onViewDashboard={() => navigate("/dashboard")}
            onStartNew={handleStartNew}
          />
        );
    }
  }

  // One photo-score badge next to "Upload Photos" instead of one per photo (both pages)
  const firstRating = draft.photos.find((p) => p.rating)?.rating ?? null;
  const photoScoreBadge = firstRating ? (
    <SourceBadge
      info={firstRating.sourceInfo}
      label="photo scores"
      note="Scores estimate photo appeal on PetFinder.my (Malaysia) — not an adoption probability."
    />
  ) : undefined;

  return (
    <main className="flex flex-1 flex-col overflow-hidden bg-slate-50">
      <header className="shrink-0 border-b border-slate-200 bg-white px-10 py-5">
        {animal && (
          <Link to={`/dashboard?animal=${encodeURIComponent(animal.id)}`} className="mb-1 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
            <ArrowLeft className="size-4" /> Back to dashboard
          </Link>
        )}
        <h1 className="text-2xl font-bold text-slate-900">{animal ? `Edit ${animal.name}` : "New Friend Profile"}</h1>
      </header>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-6xl items-start gap-6 px-10 py-8">
          <div className="flex min-w-0 flex-1 flex-col gap-5">
            {notice && (
              <div role="status" className="flex items-start justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-5 py-3 text-sm text-amber-900">
                <span>{notice}</span>
                <button type="button" onClick={() => setNotice(null)} className="shrink-0 font-medium underline underline-offset-2">
                  Dismiss
                </button>
              </div>
            )}
            {INTAKE_STEPS.map(({ step, title }) => (
              <StepSection
                key={step}
                step={step}
                title={isEdit && step === 5 ? "Review & Save" : title}
                titleExtra={step === 1 ? photoScoreBadge : undefined}
                status={getStepStatus(step, draft.completedStep)}
                expanded={expandedSteps.includes(step)}
                onToggle={() => dispatch({ type: "step/toggle", step })}
              >
                {renderStepContent(step)}
              </StepSection>
            ))}
          </div>

          <aside className="sticky top-8 w-72 shrink-0">
            <ProfileSummary draft={draft} />
          </aside>
        </div>
      </div>

      {!isEdit && (
        <IntakeFooter
          hasUnsavedChanges={hasUnsavedChanges && !savingDraft}
          lastSavedAt={lastSavedAt}
          saveError={saveError}
          onSaveDraft={handleSaveDraft}
          onDiscard={handleDiscard}
        />
      )}

      {/* blocker.state === "blocked": a navigation was stopped; wait for the user's choice */}
      {blocker.state === "blocked" && (
        <UnsavedChangesDialog
          saveLabel={isEdit ? "Save changes and leave" : "Save draft and leave"}
          message={isEdit ? "You have changes to this profile that haven't been saved." : undefined}
          onSaveAndLeave={async () => {
            if (isEdit) {
              const err = await saveEdit();
              if (err) {
                window.alert(err);
                blocker.reset();
              } else blocker.proceed();
              return;
            }
            if (await handleSaveDraft()) blocker.proceed();
            else blocker.reset(); // saving failed: stay; the footer shows the error
          }}
          onLeave={() => blocker.proceed()}
          onStay={() => blocker.reset()}
        />
      )}
    </main>
  );
}
