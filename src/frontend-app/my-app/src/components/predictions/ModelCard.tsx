// src/components/predictions/ModelCard.tsx
// One model result card: what the model predicts, which population it was trained on,
// the result (children) and the main caveats.

import type { ReactNode } from "react";
import type { ModelKey } from "@/api/types";
import { MODEL_COPY } from "@/lib/modelCopy";
import { formatTimestamp } from "@/lib/format";

interface ModelCardProps {
  modelKey: ModelKey;
  computedAt: string | null;
  children: ReactNode;
}

export default function ModelCard({ modelKey, computedAt, children }: ModelCardProps) {
  const copy = MODEL_COPY[modelKey];
  return (
    <section
      aria-labelledby={`card-${modelKey}`}
      className="flex flex-col rounded-xl border border-slate-200 bg-white p-5"
    >
      <h3 id={`card-${modelKey}`} className="text-sm font-semibold uppercase tracking-wide text-slate-700">
        {copy.title}
      </h3>
      <p className="mt-1 text-xs text-slate-500">{copy.predicts}</p>

      <div className="mt-4">{children}</div>

      <dl className="mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs text-slate-500">
        <div>
          <dt className="inline font-medium text-slate-600">Model: </dt>
          <dd className="inline">{copy.modelName}</dd>
        </div>
        <div>
          <dt className="inline font-medium text-slate-600">Trained on: </dt>
          <dd className="inline">{copy.population}</dd>
        </div>
        <div>
          <dt className="inline font-medium text-slate-600">Computed: </dt>
          <dd className="inline">{computedAt ? formatTimestamp(computedAt) : "never"}</dd>
        </div>
      </dl>

      <ul className="mt-3 list-disc space-y-1 pl-4 text-xs text-slate-500">
        {copy.notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
      </ul>
    </section>
  );
}
