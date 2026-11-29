// src/components/intake/steps/DescriptionDraftStep.tsx
// Step 4: description draft from a template (not AI); staff can edit or regenerate it

import { useState, type Dispatch } from "react";
import { Check, LoaderCircle, Pencil, RefreshCw, Undo2 } from "lucide-react";
import type { IntakeDraft } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { generateDescription } from "@/services/intakeAi";
import { draftAgeGroup } from "@/lib/intake";
import { DESCRIPTION_TEMPLATE_ID } from "@/config/rules";
import { inputClass } from "@/components/intake/formFields";
import SourceBadge from "@/components/common/SourceBadge";

interface DescriptionDraftStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function DescriptionDraftStep({ draft, dispatch }: DescriptionDraftStepProps) {
  const [loading, setLoading] = useState(false);
  // Read-only until staff click Edit
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleRegenerate() {
    setLoading(true);
    setError(null);
    try {
      const result = await generateDescription({ profile: draft.profile, attributes: draft.attributes, ageGroup: draftAgeGroup(draft) });
      dispatch({ type: "description/set", text: result.description, fromTemplate: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not regenerate.");
    } finally {
      setLoading(false);
    }
  }

  const isEdited = draft.templateDescription !== null && draft.description.trim() !== draft.templateDescription.trim();

  return (
    <div>
      <div className="mb-2 flex items-center gap-3 text-xs">
        {draft.templateDescription !== null ? (
          <span className="flex items-center gap-1 font-semibold uppercase tracking-wide text-slate-500">
            Template draft
            <SourceBadge info={{ source: "template", ruleId: DESCRIPTION_TEMPLATE_ID }} label="description" note="Filled in from a fixed template using the profile fields — not AI-generated." />
          </span>
        ) : (
          <span className="font-semibold uppercase tracking-wide text-slate-500">Description</span>
        )}
        {isEdited && editing && (
          <>
            <span className="rounded bg-amber-100 px-1.5 py-0.5 font-semibold uppercase text-amber-800">Edited by staff</span>
            <button
              type="button"
              onClick={() => draft.templateDescription !== null && dispatch({ type: "description/set", text: draft.templateDescription, fromTemplate: false })}
              className="inline-flex items-center gap-1 text-slate-500 underline underline-offset-2 hover:text-slate-800"
            >
              <Undo2 className="size-3" />
              Revert to template version
            </button>
          </>
        )}
      </div>
      <textarea
        value={draft.description}
        onChange={(e) => dispatch({ type: "description/set", text: e.target.value, fromTemplate: false })}
        disabled={loading || !editing}
        rows={5}
        aria-label="Description"
        className={inputClass + " resize-y bg-slate-50 leading-relaxed disabled:opacity-60"}
      />

      <div className="mt-4 flex gap-3">
        {!editing && (
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <Pencil className="size-3.5" />
            Edit
          </button>
        )}
        {editing && (
        <button
          type="button"
          onClick={handleRegenerate}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          {loading ? <LoaderCircle className="size-3.5 animate-spin" /> : <RefreshCw className="size-3.5" />}
          {loading ? "Regenerating..." : "Regenerate template draft"}
        </button>
        )}
        <button
          type="button"
          onClick={() => {
            setEditing(false);
            dispatch({ type: "step/complete", step: 4 });
          }}
          disabled={loading || (!draft.editingAnimalId && !draft.description.trim())}
          className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          <Check className="size-4" />
          Looks good
        </button>
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
    </div>
  );
}
