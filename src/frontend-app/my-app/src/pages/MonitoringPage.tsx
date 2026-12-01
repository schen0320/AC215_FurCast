// src/pages/MonitoringPage.tsx — Model Monitoring
// Written for shelter staff first; technical details are folded away for TFs.
//   1. Status cards (link to the dashboard with a filter)   2. Current prediction distribution
//   3. Models in plain language (+ collapsed technical details)   4. Staff feedback
// The research-prototype disclaimer lives in the "About these predictions" dialog, not here.

import { useRef, useState, type DragEvent, type KeyboardEvent, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { ChevronDown, ExternalLink, EyeOff, GripVertical, LoaderCircle, MoveDiagonal2, Plus, RotateCcw } from "lucide-react";
import type { ModelInfo, PredictionDistribution } from "@/types/api";
import { getModels, getPredictionDistribution, getStaffFeedback } from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { usePersistentState } from "@/hooks/usePersistentState";
import { POPULATION_LABELS } from "@/lib/sourceLabels";
import { formatPercent } from "@/lib/predictionDisplay";
import { MODEL_PLAIN_LANGUAGE } from "@/config/modelPlainLanguage";
import Histogram from "@/components/monitoring/Histogram";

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
        <StatusCard to="/dashboard" label="Animals in care" value={value(d?.inCare)} />
        <StatusCard to="/dashboard?predictionStatus=ok" label="Predictions available" value={value(a?.ok)} />
        <StatusCard
          to="/dashboard?predictionStatus=outside_model_window,model_error"
          label="No prediction"
          hint="In shelter over 60 days, or the model failed — use your own judgment"
          value={value(a ? a.outside_model_window + a.model_error : undefined)}
        />
        <StatusCard to="/dashboard?hasPhoto=false" label="No photo" value={value(d?.statusCounts.photoScore.no_photo)} />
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
// Three charts in one section. Each viewer can drag a chart by its grip to reorder, drag the
// corner handle to resize (width snaps to sixths of the row, height is free within limits) and
// hide it. Both handles also work with the arrow keys. The layout is kept in this browser only
// (localStorage) and the page works the same without it.

type ChartKey = "pAdoptNext30" | "remainingStayDays" | "photoScore";
interface ChartLayout {
  order: ChartKey[];
  hidden: ChartKey[];
  span: Record<ChartKey, number>; // columns out of 6 on large screens
  height: Record<ChartKey, number>; // chart height in px
}

const CHART_KEYS: ChartKey[] = ["pAdoptNext30", "remainingStayDays", "photoScore"];
const GRID_COLS = 6;
const MIN_SPAN = 2;
const MIN_H = 120;
const MAX_H = 480;
const DEFAULT_H = 160;
const DEFAULT_LAYOUT: ChartLayout = {
  order: CHART_KEYS,
  hidden: [],
  span: { pAdoptNext30: 2, remainingStayDays: 2, photoScore: 2 },
  height: { pAdoptNext30: DEFAULT_H, remainingStayDays: DEFAULT_H, photoScore: DEFAULT_H },
};
// Static class names so Tailwind keeps them
const SPAN_CLASS: Record<number, string> = {
  2: "lg:col-span-2",
  3: "lg:col-span-3",
  4: "lg:col-span-4",
  5: "lg:col-span-5",
  6: "lg:col-span-6",
};
const CHART_TITLES: Record<ChartKey, string> = {
  pAdoptNext30: "Adoption in next 30 days",
  remainingStayDays: "Remaining stay (days, any exit)",
  photoScore: "Photo score (not an adoption probability)",
};
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

// Repair a stored layout that is missing keys or has unknown / out-of-range values
function normalizeLayout(l: Partial<ChartLayout> | null | undefined): ChartLayout {
  const order = (l?.order ?? []).filter((k): k is ChartKey => CHART_KEYS.includes(k));
  for (const k of CHART_KEYS) if (!order.includes(k)) order.push(k);
  const hidden = (l?.hidden ?? []).filter((k): k is ChartKey => CHART_KEYS.includes(k));
  const span = { ...DEFAULT_LAYOUT.span };
  const height = { ...DEFAULT_LAYOUT.height };
  for (const k of CHART_KEYS) {
    const sp = l?.span?.[k];
    if (typeof sp === "number") span[k] = clamp(Math.round(sp), MIN_SPAN, GRID_COLS);
    const h = l?.height?.[k];
    if (typeof h === "number") height[k] = clamp(Math.round(h), MIN_H, MAX_H);
  }
  return { order, hidden, span, height };
}

function DistributionSection({ q }: { q: QueryLike<PredictionDistribution> }) {
  const d = q.data;
  const [stored, setStored] = usePersistentState<ChartLayout>("furcast:monitoring-charts:v2", DEFAULT_LAYOUT);
  const layout = normalizeLayout(stored);
  const visible = layout.order.filter((k) => !layout.hidden.includes(k));
  const isDefault = JSON.stringify(layout) === JSON.stringify(DEFAULT_LAYOUT);
  const gridRef = useRef<HTMLDivElement>(null);

  // ----- reorder (drag the grip, or arrow keys on it) -----
  const [dragKey, setDragKey] = useState<ChartKey | null>(null);
  const [overKey, setOverKey] = useState<ChartKey | null>(null);
  // A card is draggable only while its grip is pressed, so dragging the resize handle (or
  // selecting text) never starts a reorder
  const [armed, setArmed] = useState<ChartKey | null>(null);

  const moveTo = (k: ChartKey, target: ChartKey) => {
    if (k === target) return;
    const order = layout.order.filter((x) => x !== k);
    const before = layout.order.indexOf(k) < layout.order.indexOf(target);
    order.splice(order.indexOf(target) + (before ? 1 : 0), 0, k);
    setStored({ ...layout, order });
  };
  const moveBy = (k: ChartKey, dir: -1 | 1) => {
    const target = visible[visible.indexOf(k) + dir];
    if (target) moveTo(k, target);
  };

  // ----- resize (drag the corner handle, or arrow keys on it) -----
  const [live, setLive] = useState<{ key: ChartKey; span: number; height: number } | null>(null);
  const spanOf = (k: ChartKey) => (live?.key === k ? live.span : layout.span[k]);
  const heightOf = (k: ChartKey) => (live?.key === k ? live.height : layout.height[k]);
  const setSize = (k: ChartKey, span: number, height: number) =>
    setStored({ ...layout, span: { ...layout.span, [k]: span }, height: { ...layout.height, [k]: height } });

  const startResize = (k: ChartKey, e: ReactPointerEvent<HTMLButtonElement>) => {
    const grid = gridRef.current;
    if (!grid) return;
    e.preventDefault();
    const gap = parseFloat(getComputedStyle(grid).columnGap) || 0;
    const colW = (grid.clientWidth + gap) / GRID_COLS;
    const startX = e.clientX;
    const startY = e.clientY;
    const span0 = layout.span[k];
    const h0 = layout.height[k];
    let cur = { key: k, span: span0, height: h0 };
    const onMove = (ev: PointerEvent) => {
      cur = {
        key: k,
        span: clamp(Math.round((span0 * colW + ev.clientX - startX) / colW), MIN_SPAN, GRID_COLS),
        height: clamp(Math.round(h0 + ev.clientY - startY), MIN_H, MAX_H),
      };
      setLive(cur);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      setLive(null);
      setSize(k, cur.span, cur.height);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };
  const resizeKey = (k: ChartKey, e: KeyboardEvent<HTMLButtonElement>) => {
    const dSpan = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    const dH = e.key === "ArrowDown" ? 20 : e.key === "ArrowUp" ? -20 : 0;
    if (!dSpan && !dH) return;
    e.preventDefault();
    setSize(k, clamp(layout.span[k] + dSpan, MIN_SPAN, GRID_COLS), clamp(layout.height[k] + dH, MIN_H, MAX_H));
  };

  const hide = (k: ChartKey) => setStored({ ...layout, hidden: [...layout.hidden, k] });
  const show = (k: ChartKey) => setStored({ ...layout, hidden: layout.hidden.filter((h) => h !== k) });

  const chartProps = (k: ChartKey) => {
    if (!d) return null;
    if (k === "pAdoptNext30") return { data: d.histograms.pAdoptNext30, formatEdge: (v: number) => formatPercent(v) };
    if (k === "remainingStayDays")
      return {
        data: d.histograms.remainingStayDays,
        formatEdge: (v: number) => String(v),
        footnote: `Plus ${d.histograms.remainingStayDays.lowerBoundOnly} with only a lower bound ("At least N days").`,
      };
    return { data: d.histograms.photoScore, formatEdge: (v: number) => String(v) };
  };

  return (
    <Section
      title="Current prediction distribution"
      action={
        !isDefault && (
          <button type="button" onClick={() => setStored(DEFAULT_LAYOUT)} className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
            <RotateCcw className="size-3.5" /> Reset layout
          </button>
        )
      }
    >
      {q.error ? (
        <ErrorLine error={q.error} retry={q.reload} />
      ) : !d ? (
        <Loading />
      ) : d.inCare === 0 ? (
        <p className="text-sm text-slate-500">No animals in care.</p>
      ) : (
        <>
          {layout.hidden.length > 0 && (
            <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-500">
              Hidden:
              {layout.hidden.map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => show(k)}
                  aria-label={`Show chart: ${CHART_TITLES[k]}`}
                  className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-white px-2.5 py-0.5 text-slate-700 hover:border-teal-400 hover:text-teal-700"
                >
                  <Plus className="size-3.5" /> {CHART_TITLES[k]}
                </button>
              ))}
            </div>
          )}
          {visible.length === 0 ? (
            <p className="text-sm text-slate-500">All charts are hidden.</p>
          ) : (
            <div ref={gridRef} className="grid grid-cols-1 items-stretch gap-4 lg:grid-cols-6">
              {visible.map((k) => {
                const props = chartProps(k)!;
                const dragging = dragKey === k;
                const dropTarget = overKey === k && dragKey !== null && dragKey !== k;
                return (
                  <div
                    key={k}
                    draggable={armed === k}
                    onDragStart={(e: DragEvent<HTMLDivElement>) => {
                      if (armed !== k) return e.preventDefault();
                      e.dataTransfer.effectAllowed = "move";
                      e.dataTransfer.setData("text/plain", k); // required by Firefox
                      setDragKey(k);
                    }}
                    onDragOver={(e) => {
                      if (!dragKey) return;
                      e.preventDefault();
                      e.dataTransfer.dropEffect = "move";
                      if (overKey !== k) setOverKey(k);
                    }}
                    onDrop={(e) => {
                      e.preventDefault();
                      if (dragKey) moveTo(dragKey, k);
                      setDragKey(null);
                      setOverKey(null);
                    }}
                    onDragEnd={() => {
                      setArmed(null);
                      setDragKey(null);
                      setOverKey(null);
                    }}
                    className={
                      "relative rounded-xl transition " +
                      SPAN_CLASS[spanOf(k)] +
                      (dragging ? " opacity-40" : "") +
                      (dropTarget ? " ring-2 ring-teal-400 ring-offset-2" : "")
                    }
                  >
                    <Histogram
                      title={CHART_TITLES[k]}
                      unit="animals"
                      height={heightOf(k)}
                      {...props}
                      actions={
                        <div className="flex shrink-0 items-center gap-0.5">
                          <button
                            type="button"
                            onPointerDown={() => setArmed(k)}
                            onPointerUp={() => dragKey === null && setArmed(null)}
                            onKeyDown={(e) => {
                              const dir = e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : 0;
                              if (dir) {
                                e.preventDefault();
                                moveBy(k, dir);
                              }
                            }}
                            aria-label={`Reorder ${CHART_TITLES[k]}: drag, or use the arrow keys`}
                            title="Drag to reorder"
                            className="cursor-grab rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 active:cursor-grabbing"
                          >
                            <GripVertical className="size-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => hide(k)}
                            aria-label={`Hide ${CHART_TITLES[k]}`}
                            title="Hide"
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                          >
                            <EyeOff className="size-3.5" />
                          </button>
                        </div>
                      }
                    />
                    <button
                      type="button"
                      onPointerDown={(e) => startResize(k, e)}
                      onKeyDown={(e) => resizeKey(k, e)}
                      aria-label={`Resize ${CHART_TITLES[k]}: drag, or use the arrow keys (left/right for width, up/down for height)`}
                      title="Drag to resize"
                      className="absolute bottom-1.5 right-1.5 hidden cursor-nwse-resize touch-none rounded p-1 text-slate-300 hover:bg-slate-100 hover:text-slate-600 lg:block"
                    >
                      <MoveDiagonal2 className="size-3.5" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </>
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
