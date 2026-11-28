// src/pages/ModelsPage.tsx
// /models — "About the models": GET /models (model, W&B run, validation metrics,
// population, known limitations) plus the research-prototype disclaimer.

import { LoaderCircle } from "lucide-react";
import { api } from "@/api";
import type { ModelInfo } from "@/api/types";
import { useApiQuery } from "@/hooks/useApiQuery";
import { MODEL_COPY } from "@/lib/modelCopy";

export default function ModelsPage() {
  const q = useApiQuery(() => api.listModels(), "models");

  return (
    <main className="flex-1 overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-5xl space-y-6 px-10 py-8">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">About the models</h1>
          <p className="mt-1 text-slate-500">What each number on the dashboard means, where it comes from, and its known limits.</p>
        </div>

        {q.data && (
          <p role="note" className="rounded-xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-900">
            {q.data.disclaimer} Staff make all decisions.
          </p>
        )}

        {q.loading && !q.data && (
          <p className="flex items-center gap-2 text-slate-500">
            <LoaderCircle className="size-4 animate-spin" /> Loading…
          </p>
        )}
        {q.error && <p className="text-sm text-red-700">Could not load model information: {q.error.message}</p>}

        {q.data?.models.map((m) => <ModelSection key={m.key} info={m} />)}

        <p className="text-xs text-slate-400">
          The two Austin models and the two photo models were trained on different populations; their outputs are
          shown side by side but never combined.
        </p>
      </div>
    </main>
  );
}

function ModelSection({ info }: { info: ModelInfo }) {
  const copy = MODEL_COPY[info.key];
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      <h2 className="text-lg font-semibold text-slate-900">{copy?.title ?? info.key}</h2>
      <p className="mt-1 text-sm text-slate-600">{info.question}</p>

      <dl className="mt-4 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[160px_1fr]">
        <dt className="text-slate-500">Model</dt>
        <dd className="text-slate-800">
          <code>{info.model}</code>
          {info.artifact_version && <> · artifact {info.artifact_version}</>}
        </dd>
        <dt className="text-slate-500">W&amp;B run</dt>
        <dd className="text-slate-800">{info.wandb_run ? <code>{info.wandb_run}</code> : "— (not tracked in W&B)"}</dd>
        <dt className="text-slate-500">Served by</dt>
        <dd className="text-slate-800">{info.serving}</dd>
        <dt className="text-slate-500">Training data</dt>
        <dd className="text-slate-800">{info.training_data}</dd>
        <dt className="text-slate-500">Population</dt>
        <dd className="text-slate-800">{info.population}</dd>
      </dl>

      <h3 className="mt-5 text-sm font-semibold text-slate-700">Validation metrics</h3>
      <p className="text-xs text-slate-500">{info.validation.split}. Values copied from the project reports, not recomputed.</p>
      <table className="mt-2 w-full max-w-xl text-sm">
        <tbody>
          {Object.entries(info.validation.metrics).map(([k, v]) => (
            <tr key={k} className="border-t border-slate-100">
              <td className="py-1.5 pr-4 font-mono text-xs text-slate-600">{k}</td>
              <td className="py-1.5 text-right tabular-nums text-slate-900">{v}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 className="mt-5 text-sm font-semibold text-slate-700">Known limitations</h3>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
        {info.limitations.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-slate-400">Source: {info.source}</p>
    </section>
  );
}
