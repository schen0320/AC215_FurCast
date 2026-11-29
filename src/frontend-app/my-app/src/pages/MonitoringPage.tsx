// src/pages/MonitoringPage.tsx — Model Monitoring
// Written for shelter staff first; technical details are folded away for TFs.
//   1. Status cards (link to the dashboard with a filter)   2. Current prediction distribution
//   3. Models in plain language (+ collapsed technical details)   4. Staff feedback
// The research-prototype disclaimer lives in the "About these predictions" dialog, not here.

import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { ChevronDown, ExternalLink, LoaderCircle } from "lucide-react";
import type { ModelInfo, PredictionDistribution } from "@/types/api";
import { getModels, getPredictionDistribution, getStaffFeedback } from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { POPULATION_LABELS } from "@/lib/sourceLabels";
import { formatPercent } from "@/lib/predictionDisplay";
import { MODEL_PLAIN_LANGUAGE } from "@/config/modelPlainLanguage";
import Histogram from "@/components/monitoring/Histogram";

// Below this many animals the counts are easier to read as a table than as a chart
const SMALL_SHELTER = 20;

export default function MonitoringPage() {
  const distribution = useApiQuery(getPredictionDistribution, "distribution");

  return (
    <main className="flex-1 overflow-y-auto px-10 py-10">
      <div className="mx-auto flex max-w-5xl flex-col gap-10">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">Model Monitoring</h1>
          <p className="mt-1 text-slate-500">How the predictions look today, how good the models are, and what staff change.</p>
        </div>
        <StatusCards dist={distribution} />
        <DistributionSection q={distribution} />
        <ModelsSection />
        <FeedbackSection />
      </div>
    </main>
  );
}

// ---------- shared bits ----------

function Section({ id, title, subtitle, action, children }: { id?: string; title: string; subtitle?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={id ? `${id}-title` : undefined}>
      <div className="flex items-end justify-between gap-4">
        <div>
          <h2 id={id ? `${id}-title` : undefined} className="text-lg font-semibold text-slate-900">
            {title}
          </h2>
          {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
        </div>
        {action}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Loading() {
  return (
    <p className="flex items-center gap-2 text-sm text-slate-500">
      <LoaderCircle className="size-4 animate-spin" /> Loading…
    </p>
  );
}

function ErrorLine({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <p role="alert" className="text-sm text-red-600">
      Could not load: {error.message}{" "}
      <button type="button" onClick={retry} className="underline">
        Retry
      </button>
    </p>
  );
}

// ---------- 1. status cards ----------

interface QueryLike<T> {
  data: T | undefined;
  error: Error | undefined;
  loading: boolean;
  reload: () => void;
}

function StatusCards({ dist }: { dist: QueryLike<PredictionDistribution> }) {
  const d = dist.data;
  const a = d?.statusCounts.adoption30d;
  const value = (n: number | undefined) => (dist.error ? "–" : n ?? "…");

  return (
    <section aria-label="Today at a glance">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatusCard to="/" label="Animals in care" value={value(d?.inCare)} />
        <StatusCard to="/?predictionStatus=ok" label="Predictions OK" value={value(a?.ok)} />
        <StatusCard
          to="/?predictionStatus=outside_model_window,model_error"
          label="Need manual review"
          hint="Outside model range or model error"
          value={value(a ? a.outside_model_window + a.model_error : undefined)}
        />
        <StatusCard to="/?hasPhoto=false" label="No photo" value={value(d?.statusCounts.photoScore.no_photo)} />
      </div>
      {dist.error && <ErrorLine error={dist.error} retry={dist.reload} />}
      <p className="mt-2 text-xs text-slate-400">Click a number to see those animals on the dashboard.</p>
    </section>
  );
}

function StatusCard({ to, label, hint, value }: { to: string; label: string; hint?: string; value: ReactNode }) {
  return (
    <Link
      to={to}
      aria-label={`${label}: ${value}. Show on dashboard`}
      className="rounded-xl border border-slate-200 bg-white p-4 transition hover:border-teal-300 hover:bg-teal-50/40"
    >
      <div className="text-sm text-slate-500">{label}</div>
      <div className="mt-1 text-3xl font-bold text-slate-900">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-400">{hint}</div>}
    </Link>
  );
}

// ---------- 2. distribution ----------

function DistributionSection({ q }: { q: QueryLike<PredictionDistribution> }) {
  const d = q.data;
  return (
    <Section
      title="Current prediction distribution"
      subtitle="Today's predictions for animals in care (successful results only). A snapshot, not a comparison with the training data."
    >
      {q.error ? (
        <ErrorLine error={q.error} retry={q.reload} />
      ) : !d ? (
        <Loading />
      ) : d.inCare === 0 ? (
        <p className="text-sm text-slate-500">No animals in care.</p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          {/* key: re-apply the default view if the number of animals changes */}
          <Histogram
            key={`p-${d.inCare < SMALL_SHELTER}`}
            title="Adoption in next 30 days"
            data={d.histograms.pAdoptNext30}
            formatEdge={(v) => formatPercent(v)}
            unit="animals"
            defaultView={d.inCare < SMALL_SHELTER ? "table" : "chart"}
          />
          <Histogram
            key={`r-${d.inCare < SMALL_SHELTER}`}
            title="Remaining stay (days, any exit)"
            data={d.histograms.remainingStayDays}
            formatEdge={(v) => String(v)}
            unit="animals"
            defaultView={d.inCare < SMALL_SHELTER ? "table" : "chart"}
            footnote={`Plus ${d.histograms.remainingStayDays.lowerBoundOnly} with only a lower bound ("≥ N days").`}
          />
          <Histogram
            key={`s-${d.inCare < SMALL_SHELTER}`}
            title="Photo score (not an adoption probability)"
            data={d.histograms.photoScore}
            formatEdge={(v) => String(v)}
            unit="animals"
            defaultView={d.inCare < SMALL_SHELTER ? "table" : "chart"}
          />
        </div>
      )}
    </Section>
  );
}

// ---------- 3. models ----------

function ModelsSection() {
  const q = useApiQuery(getModels, "models");
  return (
    <Section title="The models" subtitle="What each number on the dashboard means and how far to trust it.">
      {q.error ? (
        <ErrorLine error={q.error} retry={q.reload} />
      ) : !q.data ? (
        <Loading />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {q.data.models.map((m) => (
            <ModelCard key={m.key} m={m} />
          ))}
        </div>
      )}
    </Section>
  );
}

function ModelCard({ m }: { m: ModelInfo }) {
  const plain = MODEL_PLAIN_LANGUAGE[m.key];
  return (
    <article className="flex flex-col rounded-xl border border-slate-200 bg-white p-5">
      <h3 className="font-semibold text-slate-900">{plain.title}</h3>
      <dl className="mt-3 space-y-2 text-sm">
        <div>
          <dt className="font-medium text-slate-500">What it tells you</dt>
          <dd className="text-slate-800">{plain.tellsYou}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">How accurate it is</dt>
          <dd className="text-slate-800">{plain.accuracy}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">What to watch out for</dt>
          <dd className="text-slate-800">{plain.watchOut}</dd>
        </div>
      </dl>

      <details className="group mt-4 rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
        <summary className="flex cursor-pointer list-none items-center gap-1 text-sm font-medium text-slate-600">
          <ChevronDown className="size-4 transition group-open:rotate-180" />
          Technical details
        </summary>
        <dl className="mt-3 grid grid-cols-[110px_1fr] gap-x-3 gap-y-1 text-xs">
          <dt className="text-slate-400">Model</dt>
          <dd className="text-slate-700">
            <code>{m.model}</code>
          </dd>
          <dt className="text-slate-400">Version</dt>
          <dd className="text-slate-700">
            {m.wandbRun ? (
              <a href={m.wandbUrl ?? "#"} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-teal-700 underline underline-offset-2">
                W&amp;B {m.wandbRun} <ExternalLink className="size-3" />
              </a>
            ) : (
              "Not tracked in W&B"
            )}
          </dd>
          <dt className="text-slate-400">Image</dt>
          <dd className="break-all text-slate-700">{m.image ? <code className="text-[11px]">{m.image}</code> : "Not containerised yet (TBD)"}</dd>
          <dt className="text-slate-400">Training data</dt>
          <dd className="text-slate-700">{m.trainingData}</dd>
          <dt className="text-slate-400">Population</dt>
          <dd className="text-slate-700">{POPULATION_LABELS[m.population]}</dd>
        </dl>
        <div className="mt-3 text-xs text-slate-500">{m.validation.split}</div>
        <table className="mt-1 w-full text-xs">
          <tbody>
            {Object.entries(m.validation.metrics).map(([k, v]) => (
              <tr key={k} className="border-t border-slate-200">
                <td className="py-1 font-mono text-slate-600">{k}</td>
                <td className="py-1 text-right tabular-nums text-slate-900">{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <h4 className="mt-3 text-xs font-semibold text-slate-700">Known limitations</h4>
        <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-slate-600">
          {m.limitations.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
        <p className="mt-2 text-[11px] text-slate-400">Source: {m.source}</p>
      </details>
    </article>
  );
}

// ---------- 4. staff feedback ----------

function FeedbackSection() {
  const [feedbackWindow, setFeedbackWindow] = useState<"all_time" | "recent">("all_time");
  const q = useApiQuery(() => getStaffFeedback(feedbackWindow), `feedback-${feedbackWindow}`);
  const f = q.data;
  const rate = (r: { edited: number; total: number; rate: number | null }) =>
    r.rate === null ? "No data yet" : `${formatPercent(r.rate)} (${r.edited} of ${r.total})`;

  return (
    <Section
      title="Staff feedback"
      subtitle="How often staff change model or rule results, and how suggestions are handled. This is the feedback loop for future retraining."
      action={
        <div role="radiogroup" aria-label="Time window" className="flex rounded-lg border border-slate-200 p-0.5 text-sm">
          {(["all_time", "recent"] as const).map((w) => (
            <button
              key={w}
              type="button"
              role="radio"
              aria-checked={feedbackWindow === w}
              onClick={() => setFeedbackWindow(w)}
              className={"rounded-md px-3 py-1 " + (feedbackWindow === w ? "bg-teal-50 font-medium text-teal-800" : "text-slate-600")}
            >
              {w === "all_time" ? "All time" : "Last 30 days"}
            </button>
          ))}
        </div>
      }
    >
      {q.error ? (
        <ErrorLine error={q.error} retry={q.reload} />
      ) : !f ? (
        <Loading />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <h3 className="text-sm font-semibold text-slate-800">Changes at intake ({f.publishedIntakes} published)</h3>
            <table className="mt-2 w-full text-sm">
              <tbody>
                <FbRow label="Breed changed by staff" value={rate(f.edits.breed)} />
                <FbRow label="Species changed by staff" value={rate(f.edits.species)} />
                <FbRow label="Mixed-breed flag changed" value={rate(f.edits.isMixed)} />
                <FbRow label="Suggested cover replaced" value={rate(f.edits.coverPhoto)} />
              </tbody>
            </table>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <h3 className="text-sm font-semibold text-slate-800">Suggestions (staff actions only)</h3>
            <table className="mt-2 w-full text-sm">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="py-1 font-medium">Source</th>
                  <th className="py-1 text-right font-medium">Done</th>
                  <th className="py-1 text-right font-medium">Dismissed</th>
                  <th className="py-1 text-right font-medium">Open</th>
                </tr>
              </thead>
              <tbody>
                {(["rule", "staff"] as const).map((s) => (
                  <tr key={s} className="border-t border-slate-100">
                    <td className="py-1 text-slate-700">{s === "rule" ? "Rule-generated" : "Added by staff"}</td>
                    <td className="py-1 text-right tabular-nums">{f.suggestions[s].done}</td>
                    <td className="py-1 text-right tabular-nums">{f.suggestions[s].dismissed}</td>
                    <td className="py-1 text-right tabular-nums">{f.suggestions[s].open}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Section>
  );
}

function FbRow({ label, value }: { label: string; value: string }) {
  return (
    <tr className="border-t border-slate-100">
      <td className="py-1.5 text-slate-700">{label}</td>
      <td className="py-1.5 text-right tabular-nums text-slate-900">{value}</td>
    </tr>
  );
}
