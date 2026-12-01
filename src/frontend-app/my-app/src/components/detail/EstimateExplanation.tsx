import { useId, useState } from "react";
import { ChevronDown, LoaderCircle } from "lucide-react";
import { USE_MOCK } from "@/config/env";
import { currentEstimateFacts, readExplanation, type ExplanationResponse } from "@/lib/estimateExplanation";
import { request } from "@/services/api";
import type { Animal } from "@/types/api";

export default function EstimateExplanation({ animal, reload }: { animal: Animal; reload: () => void }) {
  const regionId = useId();
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ExplanationResponse | null>(null);
  const { hasAdoption, hasStay } = currentEstimateFacts(animal);

  if (!hasAdoption && !hasStay) {
    return <p className="mt-3 text-xs text-slate-500">There are no current Austin estimates to explain.</p>;
  }

  async function open() {
    setExpanded(true);
    if (busy || result) return;
    setBusy(true);
    setError(null);
    try {
      const value = await request<unknown>(`/animals/${encodeURIComponent(animal.id)}/explain-estimates`, { method: "POST" });
      setResult(readExplanation(value, animal));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load an explanation.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-4">
      <button type="button" aria-controls={regionId} aria-expanded={expanded}
        onClick={() => expanded ? setExpanded(false) : void open()}
        className="inline-flex items-center gap-1.5 rounded border border-teal-200 px-3 py-1.5 text-sm font-semibold text-teal-700 hover:bg-teal-50">
        {busy ? <LoaderCircle aria-hidden className="size-4 animate-spin" /> : <ChevronDown aria-hidden className="size-4" />}
        {expanded ? "Hide explanation" : "Explain these estimates"}
      </button>
      <div id={regionId} hidden={!expanded} className="mt-2 rounded-lg bg-teal-50/60 p-3 text-sm text-slate-700">
        {busy && <p role="status">Loading explanation…</p>}
        {error && <div role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => void open()} className="mr-3 underline">Retry</button>
          <button type="button" onClick={reload} className="underline">Refresh animal details</button>
        </div>}
        {result && <>
          <span className="text-xs font-semibold text-teal-800">
            {result.source === "llm" ? "AI-assisted explanation" : USE_MOCK ? "Template explanation · demo" : "Template explanation"}
          </span>
          <p className="mt-1 whitespace-pre-line leading-relaxed">{result.explanation}</p>
        </>}
      </div>
    </div>
  );
}
