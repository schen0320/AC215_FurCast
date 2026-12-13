// src/components/intake/steps/ReviewPublishStep.tsx
// Step 5: read-only summary; each block has Edit to jump back to its step. Publish calls the BFF
// and then shows the predictions it returns (30-day adoption probability, remaining stay)

import { useState, type ReactNode } from "react";
import { CircleCheck, LoaderCircle, Pencil, Send } from "lucide-react";
import type { Animal } from "@/types/api";
import type { IntakeDraft } from "@/types/intake";
import { SEX_LABELS, VACCINATION_LABELS, YES_NO_UNKNOWN_LABELS, draftAgeDays, draftAgeGroup, getPublishBlockers } from "@/lib/intake";
import { descriptionOrigin } from "@/lib/descriptionDraft";
import { buildEditLog } from "@/lib/modelFeedback";
import { formatAgeDays, formatShortDate } from "@/lib/format";
import { displayAdoption, displayRemaining, formatPhotoScore } from "@/lib/predictionDisplay";
import PredictionValue from "@/components/common/PredictionValue";

interface ReviewPublishStepProps {
  draft: IntakeDraft;
  published: Animal | null;
  hasChanges: boolean; // edit mode: whether there is anything to save
  onEditStep: (step: number) => void;
  onPublish: () => Promise<string | null>; // error message or null
  onViewDashboard: () => void;
  onStartNew: () => void;
}

export default function ReviewPublishStep({ draft, published, hasChanges, onEditStep, onPublish, onViewDashboard, onStartNew }: ReviewPublishStepProps) {
  const isEdit = !!draft.editingAnimalId;
  const [publishing, setPublishing] = useState(false);
  const [publishError, setPublishError] = useState<string | null>(null);

  if (draft.completedStep === 5) {
    const a = published;
    return (
      <div className="flex flex-col items-center rounded-xl bg-teal-50 px-6 py-8 text-center">
        <CircleCheck className="size-10 text-teal-600" />
        <h3 className="mt-3 text-lg font-semibold text-slate-900">{draft.profile.name} has been published</h3>
        <p className="mt-1 text-sm text-slate-600">The profile is now on the dashboard.</p>
        {a && (
          <div className="mt-5 grid w-full max-w-lg gap-3 text-left sm:grid-cols-2">
            <div className="rounded-lg bg-white p-4">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Adoption in next 30 days</div>
              <div className="mt-1">
                <PredictionValue display={displayAdoption(a.predictions.adoption30d, a.daysInShelter)} sourceInfo={a.predictions.adoption30d.sourceInfo} label="adoption probability" />
              </div>
            </div>
            <div className="rounded-lg bg-white p-4">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Est. remaining stay</div>
              <div className="text-[11px] text-slate-400">until any exit, not only adoption</div>
              <div className="mt-1">
                <PredictionValue display={displayRemaining(a.predictions.remainingStay, a.daysInShelter)} sourceInfo={a.predictions.remainingStay.sourceInfo} label="remaining stay" align="right" />
              </div>
            </div>
          </div>
        )}
        <div className="mt-5 flex gap-3">
          <button type="button" onClick={onViewDashboard} className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700">
            View on Dashboard
          </button>
          <button type="button" onClick={onStartNew} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
            Start new intake
          </button>
        </div>
      </div>
    );
  }

  const blockers = getPublishBlockers(draft);

  async function handlePublish() {
    setPublishing(true);
    setPublishError(null);
    setPublishError(await onPublish());
    setPublishing(false);
  }

  const { profile: p, attributes: attrs } = draft;
  const cover = draft.photos.find((ph) => ph.id === draft.coverPhotoId);
  const others = draft.photos.filter((ph) => ph.id !== draft.coverPhotoId);
  // "Edited" = staff changed a model/rule suggestion during intake; not shown when editing an existing animal
  const edited = new Set(isEdit ? [] : buildEditLog(draft).map((e) => e.field));
  const ageDays = draftAgeDays(draft);
  const ageGroup = draftAgeGroup(draft);
  const origin = descriptionOrigin(draft);
  const descriptionEdited = draft.templateDescription !== null && origin === "staff";

  return (
    <div className="space-y-4">
      <ReviewBlock title="Photos" onEdit={() => onEditStep(1)} edited={edited.has("coverPhoto")}>
        <div className="flex items-start gap-4">
          {cover && <img src={cover.previewUrl} alt="Cover" className="h-24 w-32 shrink-0 rounded-lg object-cover" />}
          <div className="text-sm text-slate-600">
            <div>
              {draft.photos.length} photo{draft.photos.length === 1 ? "" : "s"}
              {cover?.rating?.displayScore != null && <> • cover score {formatPhotoScore(cover.rating.displayScore)} (PetFinder.my)</>}
            </div>
            {others.length > 0 && (
              <div className="mt-2 flex gap-1.5">
                {others.map((ph) => (
                  <img key={ph.id} src={ph.previewUrl} alt={ph.fileName} title={ph.fileName} className="size-10 rounded object-cover opacity-80" />
                ))}
              </div>
            )}
          </div>
        </div>
      </ReviewBlock>

      <ReviewBlock title="Attributes" onEdit={() => onEditStep(2)}>
        {attrs ? (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
            <Item label="Species" edited={edited.has("species")}>{attrs.species ?? <Missing />}</Item>
            <Item label="Breed" edited={edited.has("breed")}>
              {attrs.breedAtIntake || <Missing />}
              {attrs.isMixed && " (mixed)"}
            </Item>
            <Item label="Age">{ageDays === null || Number.isNaN(ageDays) ? <Missing /> : `${formatAgeDays(ageDays)}${ageGroup ? ` · ${ageGroup}` : ""}`}</Item>
            <Item label="Coat color">{attrs.colorAtIntake || <Missing />}</Item>
            <Item label="Mixed breed" edited={edited.has("isMixed")}>{attrs.isMixed ? "Yes" : "No"}</Item>
          </dl>
        ) : (
          <Missing />
        )}
      </ReviewBlock>

      <ReviewBlock title="Profile details" onEdit={() => onEditStep(3)}>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
          <Item label="Name">{p.name || <Missing />}</Item>
          <Item label="Sex at intake">{p.sexAtIntake ? SEX_LABELS[p.sexAtIntake] : <Missing />}</Item>
          <Item label="Intake date">{p.intakeDate ? formatShortDate(p.intakeDate) : <Missing />}</Item>
          <Item label="Intake type">{p.intakeType || <Missing />}</Item>
          <Item label="Intake condition">{p.intakeCondition || <Missing />}</Item>
          <Item label="Spayed / Neutered">{p.spayedNeutered === null ? <Missing /> : p.spayedNeutered ? "Yes" : "No"}</Item>
          <Item label="Vaccination">{VACCINATION_LABELS[p.vaccination]}</Item>
          <Item label="Good with kids">{YES_NO_UNKNOWN_LABELS[p.goodWithKids]}</Item>
          <Item label="Good with dogs">{YES_NO_UNKNOWN_LABELS[p.goodWithDogs]}</Item>
          <Item label="Good with cats">{YES_NO_UNKNOWN_LABELS[p.goodWithCats]}</Item>
          <Item label="Special needs" wide>{p.specialNeeds || "None observed"}</Item>
          <Item label="Behavior notes" wide>{p.behaviorNotes || <Missing />}</Item>
        </dl>
      </ReviewBlock>

      <ReviewBlock title="Description" onEdit={() => onEditStep(4)} edited={descriptionEdited}>
        <p className="mb-2 text-xs font-medium text-slate-500">{origin === "llm" ? "AI draft" : origin === "template" ? "Template draft" : "Staff description"}</p>
        {draft.description ? <p className="text-sm leading-relaxed text-slate-700">{draft.description}</p> : <Missing />}
      </ReviewBlock>

      <div className="flex items-center gap-4 border-t border-slate-200 pt-4">
        <button
          type="button"
          onClick={handlePublish}
          disabled={publishing || blockers.length > 0 || (isEdit && !hasChanges)}
          className="inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-lg bg-teal-600 px-5 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {publishing ? <LoaderCircle className="size-4 animate-spin" /> : <Send className="size-4" />}
          {isEdit ? (publishing ? "Saving..." : "Save changes") : publishing ? "Publishing and scoring..." : "Publish"}
        </button>
        {blockers.length > 0 && <span className="text-sm text-slate-500">Add {blockers.join(", ")} before {isEdit ? "saving" : "publishing"}.</span>}
        {isEdit && !hasChanges && blockers.length === 0 && (
          <span className="text-sm text-slate-500">No changes yet. Changing intake details makes the server recompute the predictions.</span>
        )}
      </div>
      {publishError && (
        <p role="alert" className="text-sm text-red-600">
          {publishError}
        </p>
      )}
    </div>
  );
}

function ReviewBlock({ title, onEdit, edited = false, children }: { title: string; onEdit: () => void; edited?: boolean; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-700">{title}</h3>
          {edited && <EditedTag />}
        </div>
        <button type="button" onClick={onEdit} className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:text-teal-900">
          <Pencil className="size-3" />
          Edit
        </button>
      </div>
      {children}
    </div>
  );
}

function Item({ label, edited = false, wide = false, children }: { label: string; edited?: boolean; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? "col-span-2" : ""}>
      <dt className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-slate-400">
        {label}
        {edited && <EditedTag />}
      </dt>
      <dd className="mt-0.5 text-sm text-slate-900">{children}</dd>
    </div>
  );
}

function EditedTag() {
  return (
    <span title="Changed from the model or rule suggestion" className="rounded bg-amber-100 px-1 py-px text-[10px] font-semibold uppercase tracking-normal text-amber-800">
      Edited
    </span>
  );
}

function Missing() {
  return <span className="text-slate-400">Not provided</span>;
}
