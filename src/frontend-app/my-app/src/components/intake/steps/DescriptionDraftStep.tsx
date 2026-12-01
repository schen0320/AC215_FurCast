// Step 4: review the description, request another draft or write/edit it yourself.
import { useState, type Dispatch } from "react";
import { Check, LoaderCircle, RefreshCw, Undo2 } from "lucide-react";
import type { IntakeDraft } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { generateDescription } from "@/services/intakeAi";
import { descriptionOrigin, descriptionSnapshot, stillMatches, type DescriptionSnapshot, type GeneratedDescription } from "@/lib/descriptionDraft";
import { draftAgeGroup } from "@/lib/intake";
import { DESCRIPTION_TEMPLATE_ID } from "@/config/rules";
import { inputClass } from "@/components/intake/formFields";
import SourceBadge from "@/components/common/SourceBadge";

interface Props { draft: IntakeDraft; dispatch: Dispatch<IntakeAction> }
type Offer = { result: GeneratedDescription; snapshot: DescriptionSnapshot };

export default function DescriptionDraftStep({ draft, dispatch }: Props) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [proposal, setProposal] = useState<Offer | null>(null);
  const visible = proposal && stillMatches(draft, proposal.snapshot) ? proposal : null;

  async function handleRegenerate() {
    const snapshot = descriptionSnapshot(draft);
    setProposal(null);
    setLoading(true);
    setError(null);
    try {
      const result = await generateDescription({ profile: draft.profile, attributes: draft.attributes, ageGroup: draftAgeGroup(draft) });
      if (snapshot.description.trim()) setProposal({ result, snapshot });
      else dispatch({ type: "description/generated", result, snapshot });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not regenerate.");
    } finally {
      setLoading(false);
    }
  }

  const source = descriptionOrigin(draft);
  const isEdited = draft.templateDescription !== null && source === "staff";
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-3 text-xs">
        <span className="flex items-center gap-1 font-semibold uppercase tracking-wide text-slate-500">
          {source === "llm" ? "AI draft" : source === "template" ? "Template draft" : isEdited ? "Edited by staff" : "Staff description"}
          <SourceBadge info={source === "template" ? { source, ruleId: DESCRIPTION_TEMPLATE_ID } : { source }}
            label="description" note={source === "template" ? "Written with a fixed template, without AI." :
            source === "llm" ? "Drafted from the recorded profile. Review before publishing." : undefined} />
        </span>
        {isEdited && (
          <button type="button" onClick={() => {
            if (draft.templateDescription !== null) dispatch({ type: "description/set", text: draft.templateDescription });
            setProposal(null);
          }} className="inline-flex items-center gap-1 text-slate-500 underline underline-offset-2 hover:text-slate-800">
            <Undo2 className="size-3" /> Revert to {draft.generatedDescriptionSource === "llm" ? "AI" : "template"} draft
          </button>
        )}
      </div>
      <textarea value={draft.description} onChange={(e) => {
        dispatch({ type: "description/set", text: e.target.value }); setProposal(null);
      }} rows={5} aria-label="Description" className={inputClass + " resize-y bg-slate-50 leading-relaxed"} />

      {visible && <div className="my-3 rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm" role="status">
        <strong>{visible.result.source === "llm" ? "New AI draft" : "New template draft"}</strong>
        <p className="my-2 whitespace-pre-line">{visible.result.description}</p>
        <button type="button" className="mr-4 font-semibold text-teal-800 underline" onClick={() => {
          dispatch({ type: "description/generated", ...visible }); setProposal(null);
        }}>Use this draft</button>
        <button type="button" className="text-slate-700 underline" onClick={() => setProposal(null)}>Keep my text</button>
      </div>}

      <div className="mt-4 flex gap-3">
        <button type="button" onClick={handleRegenerate} disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">
          {loading ? <LoaderCircle className="size-3.5 animate-spin" /> : <RefreshCw className="size-3.5" />}
          {loading ? "Drafting..." : draft.description.trim() ? "Regenerate" : "Draft description"}
        </button>
        <button type="button" onClick={() => dispatch({ type: "step/complete", step: 4 })}
          disabled={loading || (!draft.editingAnimalId && !draft.description.trim())}
          className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300">
          <Check className="size-4" /> Looks good
        </button>
      </div>
      {error && <p className="mt-3 text-sm text-red-600" role="alert">{error} You can still edit the text above.</p>}
    </div>
  );
}
