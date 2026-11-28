// src/components/intake/steps/DescriptionDraftStep.tsx
// Step 3: adoption description. The draft comes from a fixed text template filled with
// the profile fields — there is no text-generation model in FurCast.

import type { Dispatch } from "react";
import { Check, RefreshCw, Undo2 } from "lucide-react";
import type { IntakeDraft } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { draftDescriptionFromTemplate } from "@/lib/intake";
import { inputClass } from "@/components/intake/formFields";

export default function DescriptionDraftStep({ draft, dispatch }: { draft: IntakeDraft; dispatch: Dispatch<IntakeAction> }) {
  const locked = draft.registeredAnimalId !== null;
  const isEdited = draft.templateDescription !== null && draft.description.trim() !== draft.templateDescription.trim();

  return (
    <fieldset disabled={locked}>
      <p className="mb-3 text-sm text-slate-500">
        Starting text is filled in from a simple template using the details above (not AI). Edit freely.
      </p>
      {isEdited && !locked && (
        <div className="mb-2 flex items-center gap-3 text-xs">
          <span className="rounded bg-amber-100 px-1.5 py-0.5 font-semibold uppercase text-amber-800">Edited by staff</span>
          <button
            type="button"
            onClick={() => draft.templateDescription !== null && dispatch({ type: "description/set", text: draft.templateDescription, fromTemplate: false })}
            className="inline-flex items-center gap-1 text-slate-500 underline underline-offset-2 hover:text-slate-800"
          >
            <Undo2 className="size-3" /> Revert to template text
          </button>
        </div>
      )}
      <textarea
        value={draft.description}
        onChange={(e) => dispatch({ type: "description/set", text: e.target.value, fromTemplate: false })}
        rows={5}
        aria-label="Description"
        className={inputClass + " resize-y bg-slate-50 leading-relaxed"}
      />
      {!locked && (
        <div className="mt-4 flex gap-3">
          <button
            type="button"
            onClick={() => dispatch({ type: "description/set", text: draftDescriptionFromTemplate(draft), fromTemplate: true })}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="size-3.5" /> Refill from template
          </button>
          <button
            type="button"
            onClick={() => dispatch({ type: "step/complete", step: 3 })}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-teal-700"
          >
            <Check className="size-4" /> {draft.description.trim() ? "Looks good" : "Skip"}
          </button>
        </div>
      )}
    </fieldset>
  );
}
