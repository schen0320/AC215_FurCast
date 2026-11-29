// src/pages/MonitoringPage.tsx — Model Monitoring (plan v2.1 §1.4)
// 1. Models in service (GET /models)   2. Service health (GET /monitoring/services)
// 3. Current prediction distribution for animals in care (GET /monitoring/predictions) — not drift
// 4. Staff feedback (GET /monitoring/feedback)

import { useState, type ReactNode } from "react";
import { CircleAlert, CircleCheck, CircleHelp, ExternalLink, LoaderCircle, RefreshCw } from "lucide-react";
import type { ModelInfo, PredictionStatus, ServiceHealth, StatusCounts } from "@/types/api";
import { getModels, getPredictionDistribution, getServiceHealth, getStaffFeedback } from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { POPULATION_LABELS } from "@/lib/sourceLabels";
import { formatTimestamp } from "@/lib/format";
import { formatPercent } from "@/lib/predictionDisplay";
import Histogram from "@/components/monitoring/Histogram";

const MODEL_TITLES: Record<string, string> = {
  adoption30d: "Adoption in the next 30 days",
  remainingStay: "Remaining stay (until any exit)",
  photoScore: "Photo score (Pawpularity)",
  breed: "Breed identification",
};

export default function MonitoringPage() {
  return (
    <main className="flex-1 overflow-y-auto px-10 py-10">
      <div className="mx-auto flex max-w-5xl flex-col gap-10">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">Model Monitoring</h1>
          <p className="mt-1 text-slate-500">Which models are in service, whether they are reachable, what they currently predict, and how staff respond.</p>
        </div>
        <ModelsSection />
        <ServicesSection />
        <DistributionSection />
        <FeedbackSection />
      </div>
    </main>
  );
}

function Section({ title, subtitle, action, children }: { title: string; subtitle?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section>
      <div className="flex items-end justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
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
      <button onClick={retry} className="underline">
        Retry
      </button>
    </p>
  );
}

// ---------- 1. models ----------
function ModelsSection() {
  const q = useApiQuery(getModels, "models");
  return (
    <Section title="Models in service" subtitle="Metrics are copied from the project reports; the split each one was measured on is shown next to it.">
      {q.error ? <ErrorLine error={q.error} retry={q.reload} /> : !q.data ? <Loading /> : (
        <>
          <p className="mb-4 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">{q.data.disclaimer}</p>
          <div className="grid gap-4 lg:grid-cols-2">
            {q.data.models.map((m) => (
              <ModelCard key={m.key} m={m} />
            ))}
          </div>
        </>
      )}
    </Section>
  );
}

function ModelCard({ m }: { m: ModelInfo }) {
  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5">
      <h3 className="font-semibold text-slate-900">{MODEL_TITLES[m.key] ?? m.key}</h3>
      <p className="mt-1 text-sm text-slate-600">{m.question}</p>
      <dl className="mt-3 grid grid-cols-[110px_1fr] gap-x-3 gap-y-1 text-xs">
        <dt className="text-slate-400">Model</dt>
        <dd className="text-slate-700"><code>{m.model}</code></dd>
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
            <tr key={k} className="border-t border-slate-100">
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
    </article>
  );
}

// ---------- 2. services ----------
const STATUS_UI: Record<ServiceHealth["services"][number]["status"], { label: string; icon: ReactNode; cls: string }> = {
  up: { label: "Up", icon: <CircleCheck className="size-4" />, cls: "text-teal-700" },
  down: { label: "Down", icon: <CircleAlert className="size-4" />, cls: "text-red-700" },
  unknown: { label: "Unknown", icon: <CircleHelp className="size-4" />, cls: "text-slate-500" },
};

function ServicesSection() {
  const q = useApiQuery(getServiceHealth, "services");
  return (
    <Section
      title="Service health"
      subtitle="Checked by the BFF one after another and cached for 5 minutes. A check can wake the Cloud Run instance."
      action={
        <button onClick={q.reload} disabled={q.loading} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50">
          <RefreshCw className={"size-3.5 " + (q.loading ? "animate-spin" : "")} /> Refresh
        </button>
      }
    >
      {q.error ? <ErrorLine error={q.error} retry={q.reload} /> : !q.data ? <Loading /> : (
        <div className="rounded-xl border border-slate-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">Service</th>
                <th className="px-4 py-2 font-medium">Status</th>
                <th className="px-4 py-2 font-medium">What "up" means</th>
                <th className="px-4 py-2 text-right font-medium">HTTP</th>
                <th className="px-4 py-2 text-right font-medium">Latency</th>
              </tr>
            </thead>
            <tbody>
              {q.data.services.map((s) => (
                <tr key={s.key} className="border-t border-slate-100 align-top">
                  <td className="px-4 py-3 text-slate-800">
                    {s.name}
                    {s.detail && <div className="text-xs text-slate-400">{s.detail}</div>}
                  </td>
                  <td className="px-4 py-3">
                    <span className={"inline-flex items-center gap-1 font-medium " + STATUS_UI[s.status].cls}>
                      {STATUS_UI[s.status].icon}
                      {STATUS_UI[s.status].label}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {s.healthMeaning === "models_loaded" ? "Models loaded (startup sample prediction passed)" : "Process alive only — models are not checked"}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">{s.httpStatus ?? "—"}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">{s.latencyMs === null ? "—" : `${s.latencyMs.toLocaleString()} ms`}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-400">Checked {formatTimestamp(q.data.checkedAt)}</p>
        </div>
      )}
    </Section>
  );
}

// ---------- 3. distribution ----------
const STATUS_ORDER: PredictionStatus[] = ["ok", "model_error", "outside_model_window", "no_photo", "not_available"];
const STATUS_LABELS: Record<PredictionStatus, string> = {
  ok: "OK",
  model_error: "Model error",
  outside_model_window: "Outside model range (> 60 days)",
  no_photo: "No photo",
  not_available: "Not available",
};

function DistributionSection() {
  const q = useApiQuery(getPredictionDistribution, "distribution");
  const d = q.data;
  return (
    <Section
      title="Current prediction distribution for animals in care"
      subtitle="Latest successful predictions only. This is a snapshot of today's values, not a drift check — nothing is compared with the training data."
    >
      {q.error ? <ErrorLine error={q.error} retry={q.reload} /> : !d ? <Loading /> : d.inCare === 0 ? (
        <p className="text-sm text-slate-500">No animals in care.</p>
      ) : (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-sm text-slate-600">
              <span className="text-2xl font-bold text-slate-900">{d.inCare}</span> animals in care on {d.asOf}
            </div>
            <table className="mt-3 w-full text-sm">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="py-1 font-medium">Prediction status</th>
                  <th className="py-1 text-right font-medium">Adoption (30 d)</th>
                  <th className="py-1 text-right font-medium">Remaining stay</th>
                  <th className="py-1 text-right font-medium">Photo score</th>
                </tr>
              </thead>
              <tbody>
                {STATUS_ORDER.map((s) => (
                  <StatusRow key={s} status={s} counts={[d.statusCounts.adoption30d, d.statusCounts.remainingStay, d.statusCounts.photoScore]} />
                ))}
              </tbody>
            </table>
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <Histogram title="Adoption in next 30 days" data={d.histograms.pAdoptNext30} formatEdge={(v) => formatPercent(v)} unit="animals" />
            <Histogram
              title="Median remaining stay (days, any exit)"
              data={d.histograms.remainingStayDays}
              formatEdge={(v) => String(v)}
              unit="animals"
              footnote={`Plus ${d.histograms.remainingStayDays.lowerBoundOnly} with only a lower bound (median beyond the 90-day curve; shown as "≥ N days").`}
            />
            <Histogram title="Photo score (PetFinder.my, not adoption probability)" data={d.histograms.photoScore} formatEdge={(v) => String(v)} unit="animals" />
          </div>
        </div>
      )}
    </Section>
  );
}

function StatusRow({ status, counts }: { status: PredictionStatus; counts: StatusCounts[] }) {
  return (
    <tr className="border-t border-slate-100">
      <td className="py-1 text-slate-700">{STATUS_LABELS[status]}</td>
      {counts.map((c, i) => (
        <td key={i} className="py-1 text-right tabular-nums text-slate-900">
          {c[status]}
        </td>
      ))}
    </tr>
  );
}

// ---------- 4. feedback ----------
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
            <button key={w} role="radio" aria-checked={feedbackWindow === w} onClick={() => setFeedbackWindow(w)} className={"rounded-md px-3 py-1 " + (feedbackWindow === w ? "bg-teal-50 font-medium text-teal-800" : "text-slate-600")}>
              {w === "all_time" ? "All time" : "Last 30 days"}
            </button>
          ))}
        </div>
      }
    >
      {q.error ? <ErrorLine error={q.error} retry={q.reload} /> : !f ? <Loading /> : (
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
