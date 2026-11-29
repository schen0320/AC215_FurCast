// src/components/dashboard/AboutPredictionsDialog.tsx
// "About these predictions": what each model predicts, its training population and known
// limitations (GET /models), the source-badge legend, and a link to Model Monitoring.

import { useEffect, useRef } from "react";
import { Link } from "react-router";
import { Info, LoaderCircle, X } from "lucide-react";
import { getModels } from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { POPULATION_LABELS, SOURCE_LABELS, SOURCE_LEGEND } from "@/lib/sourceLabels";
import type { SourceType } from "@/types/api";

const TITLES: Record<string, string> = {
  adoption30d: "Adoption in the next 30 days",
  remainingStay: "Estimated remaining stay (until any exit)",
  photoScore: "Photo score (Pawpularity) — not an adoption probability",
  breed: "Breed candidates",
};

export default function AboutPredictionsDialog({ onClose }: { onClose: () => void }) {
  const q = useApiQuery(getModels, "models");
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="about-title"
        onClick={(e) => e.stopPropagation()}
        className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-xl bg-white p-6 shadow-xl"
      >
        <div className="flex items-start justify-between">
          <h2 id="about-title" className="text-lg font-semibold text-slate-900">
            About these predictions
          </h2>
          <button ref={closeRef} onClick={onClose} aria-label="Close" className="rounded-full p-1.5 text-slate-500 hover:bg-slate-100">
            <X className="size-5" />
          </button>
        </div>

        {q.loading && (
          <p className="mt-4 flex items-center gap-2 text-sm text-slate-500">
            <LoaderCircle className="size-4 animate-spin" /> Loading model information…
          </p>
        )}
        {q.error && (
          <p role="alert" className="mt-4 text-sm text-red-600">
            Could not load model information: {q.error.message}{" "}
            <button onClick={q.reload} className="underline">
              Retry
            </button>
          </p>
        )}

        {q.data && (
          <>
            <p className="mt-3 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">{q.data.disclaimer}</p>
            <div className="mt-4 space-y-4">
              {q.data.models.map((m) => (
                <section key={m.key} className="rounded-lg border border-slate-200 p-4">
                  <h3 className="text-sm font-semibold text-slate-900">{TITLES[m.key] ?? m.key}</h3>
                  <p className="mt-1 text-sm text-slate-600">{m.question}</p>
                  <p className="mt-2 text-xs text-slate-500">
                    Model <code>{m.model}</code>
                    {m.wandbRun && <> · W&amp;B run <code>{m.wandbRun}</code></>} · Trained on {POPULATION_LABELS[m.population]}
                  </p>
                  <ul className="mt-2 list-disc space-y-0.5 pl-5 text-xs text-slate-600">
                    {m.limitations.map((l) => (
                      <li key={l}>{l}</li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </>
        )}

        <h3 className="mt-6 text-sm font-semibold text-slate-900">What the <Info className="inline size-3.5" /> badges mean</h3>
        <dl className="mt-2 space-y-2 text-sm">
          {(Object.keys(SOURCE_LEGEND) as SourceType[]).map((s) => (
            <div key={s}>
              <dt className="font-medium text-slate-800">{SOURCE_LABELS[s]}</dt>
              <dd className="text-slate-600">{SOURCE_LEGEND[s]}</dd>
            </div>
          ))}
        </dl>

        <p className="mt-6 text-sm">
          <Link to="/monitoring" onClick={onClose} className="font-semibold text-teal-700 underline underline-offset-2">
            Model Monitoring
          </Link>{" "}
          shows validation metrics, service health and the current prediction distribution.
        </p>
      </div>
    </div>
  );
}
