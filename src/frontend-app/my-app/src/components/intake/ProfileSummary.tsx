// src/components/intake/ProfileSummary.tsx
// Right-hand summary card: cover, name, attributes, progress of the 5 steps (all derived from the draft)

import { Check, PawPrint } from "lucide-react";
import type { IntakeDraft } from "@/types/intake";
import { INTAKE_STEPS, draftAgeGroup, getStepStatus } from "@/lib/intake";
import { AGE_GROUP_HINTS } from "@/config/rules";

export default function ProfileSummary({ draft }: { draft: IntakeDraft }) {
  const cover = draft.photos.find((p) => p.id === draft.coverPhotoId);
  const attrs = draft.attributes;
  const name = draft.profile.name.trim();
  const ageGroup = draftAgeGroup(draft);
  const parts = attrs
    ? [attrs.species, attrs.breedAtIntake ? `${attrs.breedAtIntake}${attrs.isMixed ? " mix" : ""}` : null, ageGroup ? `${ageGroup} (${AGE_GROUP_HINTS[ageGroup]})` : null].filter(Boolean)
    : [];

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="font-semibold text-slate-900">Profile Summary</h2>

      {cover ? (
        <img src={cover.previewUrl} alt="Cover" className="mt-4 aspect-[4/3] w-full rounded-lg object-cover" />
      ) : (
        <div className="mt-4 flex aspect-[4/3] w-full items-center justify-center rounded-lg bg-slate-100 text-slate-300">
          <PawPrint className="size-10" />
        </div>
      )}

      <div className="mt-4 text-lg font-bold text-slate-900">{name || <span className="text-slate-400">Unnamed friend</span>}</div>

      {attrs ? (
        <div className="mt-1 space-y-0.5 text-sm text-slate-500">
          <div>{parts.length ? parts.join(" • ") : "Attributes not set"}</div>
          {attrs.colorAtIntake && <div>{attrs.colorAtIntake}</div>}
        </div>
      ) : (
        <div className="mt-1 text-sm text-slate-400">Attributes appear after photo rating &amp; breed estimate.</div>
      )}

      <ul className="mt-5 space-y-2.5">
        {INTAKE_STEPS.map(({ step, summaryLabel }) => {
          const status = getStepStatus(step, draft.completedStep);
          return (
            <li key={step} className="flex items-center gap-2 text-sm">
              {status === "completed" ? (
                <Check className="size-4 text-teal-600" />
              ) : (
                <span className="flex size-4 items-center justify-center">
                  <span className={"size-2.5 rounded-full " + (status === "active" ? "bg-teal-600 ring-4 ring-teal-100" : "bg-slate-300")} />
                </span>
              )}
              <span className={status === "active" ? "font-semibold text-teal-800" : status === "completed" ? "text-slate-600" : "text-slate-400"}>
                {draft.editingAnimalId && step === 5 ? "Review & save" : draft.editingAnimalId && step === 2 ? "Basic info" : summaryLabel}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
