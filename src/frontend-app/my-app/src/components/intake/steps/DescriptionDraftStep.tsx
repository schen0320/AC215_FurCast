// src/components/intake/steps/DescriptionDraftStep.tsx
// 步骤 4：AI 生成的描述，可以直接编辑或重新生成

import { useState, type Dispatch } from "react";
import { Check, LoaderCircle, RefreshCw, Undo2 } from "lucide-react";
import type { IntakeDraft } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { generateDescription } from "@/services/intakeAi";
import { inputClass } from "@/components/intake/formFields";

interface DescriptionDraftStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function DescriptionDraftStep({ draft, dispatch }: DescriptionDraftStepProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleRegenerate() {
    if (!draft.attributes) return;
    setLoading(true);
    setError(null);
    try {
      const result = await generateDescription({ profile: draft.profile, attributes: draft.attributes });
      dispatch({ type: "description/set", text: result.description, fromAi: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not regenerate.");
    } finally {
      setLoading(false);
    }
  }

  // 员工改过 AI 生成的文字吗？（和 aiDescription 比较，现算）
  const isEdited =
    draft.aiDescription !== null && draft.description.trim() !== draft.aiDescription.trim();

  return (
    <div>
      {isEdited && (
        <div className="mb-2 flex items-center gap-3 text-xs">
          <span className="rounded bg-amber-100 px-1.5 py-0.5 font-semibold uppercase text-amber-800">
            Edited by staff
          </span>
          <button
            type="button"
            onClick={() =>
              draft.aiDescription !== null &&
              dispatch({ type: "description/set", text: draft.aiDescription, fromAi: false })
            }
            className="inline-flex items-center gap-1 text-slate-500 underline underline-offset-2 hover:text-slate-800"
          >
            <Undo2 className="size-3" />
            Revert to AI version
          </button>
        </div>
      )}
      <textarea
        value={draft.description}
        // 员工手动修改：fromAi = false，不覆盖 aiDescription
        onChange={(e) => dispatch({ type: "description/set", text: e.target.value, fromAi: false })}
        disabled={loading}
        rows={5}
        className={inputClass + " resize-y bg-slate-50 leading-relaxed disabled:opacity-60"}
      />

      <div className="mt-4 flex gap-3">
        <button
          type="button"
          onClick={handleRegenerate}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          {loading ? <LoaderCircle className="size-3.5 animate-spin" /> : <RefreshCw className="size-3.5" />}
          {loading ? "Regenerating..." : "Regenerate"}
        </button>
        <button
          type="button"
          onClick={() => dispatch({ type: "step/complete", step: 4 })}
          disabled={loading || !draft.description.trim()}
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
