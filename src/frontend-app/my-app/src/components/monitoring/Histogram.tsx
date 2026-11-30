// src/components/monitoring/Histogram.tsx
// Single-series histogram (dataviz skill): one hue, bars <= 24px with a 4px rounded top and a
// square base on one baseline, 2px gap, hairline axis, per-bar tooltip on hover AND keyboard
// focus (hit area = full band). Each bar also has an aria-label with its range and count.

import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Histogram as HistogramData } from "@/types/api";

interface HistogramProps {
  title: string;
  data: HistogramData;
  formatEdge: (v: number) => string;
  unit: string; // "animals"
  footnote?: string;
  height?: number; // chart height in px (default depends on width)
  actions?: ReactNode; // controls shown next to the title (e.g. move / resize / hide)
}

// The SVG is drawn at the card's real pixel width (measured), so text and bars keep the same
// size whether the card is small, medium or large.
const DEFAULT_W = 520;
const PAD = { top: 12, right: 18, bottom: 28, left: 28 }; // right: room for the last edge label (e.g. "100%")
const BAR_MAX = 24;
const RADIUS = 4;

export default function Histogram({ title, data, formatEdge, unit, footnote, height, actions }: HistogramProps) {
  const [active, setActive] = useState<number | null>(null);
  const figRef = useRef<HTMLElement>(null);
  const [W, setW] = useState(DEFAULT_W);
  useEffect(() => {
    const el = figRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([entry]) => setW(Math.max(200, Math.round(entry.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const H = height ?? (W > 700 ? 220 : 160); // wide cards get a little more height by default
  const n = data.counts.length;
  const max = Math.max(1, ...data.counts);
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const band = plotW / n;
  const barW = Math.min(BAR_MAX, band - 2); // 2px gap between adjacent bars
  const total = data.counts.reduce((a, b) => a + b, 0);
  const label = (i: number) => `${formatEdge(data.binEdges[i])}–${formatEdge(data.binEdges[i + 1])}`;
  const yTicks = max <= 4 ? Array.from({ length: max + 1 }, (_, i) => i) : [0, Math.round(max / 2), max];

  return (
    <figure ref={figRef} className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-4">
      {/* min-h: room for a two-line title, so plots in the same row start at the same height */}
      <figcaption className="flex min-h-10 items-start justify-between gap-3">
        <span className="text-sm font-semibold text-slate-800">{title}</span>
        {actions}
      </figcaption>

      {total === 0 ? (
        <p className="py-10 text-center text-sm text-slate-400">No current values to show.</p>
      ) : (
        <div className="relative mt-2">
          <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block max-w-full" role="img" aria-label={`${title}: ${total} ${unit}`}>
            {yTicks.map((t) => {
              const y = PAD.top + plotH - (t / max) * plotH;
              return (
                <g key={t}>
                  <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} stroke="#eef2f6" strokeWidth={1} />
                  <text x={PAD.left - 6} y={y + 3} textAnchor="end" fontSize={10} fill="#94a3b8" className="tabular-nums">
                    {t}
                  </text>
                </g>
              );
            })}
            <line x1={PAD.left} x2={W - PAD.right} y1={PAD.top + plotH} y2={PAD.top + plotH} stroke="#cbd5e1" strokeWidth={1} />
            {data.counts.map((c, i) => {
              const x = PAD.left + i * band + (band - barW) / 2;
              const h = (c / max) * plotH;
              const y = PAD.top + plotH - h;
              const r = Math.min(RADIUS, h / 2, barW / 2);
              // rounded top, square base
              const d = h > 0 ? `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + barW - r} Q${x + barW},${y} ${x + barW},${y + r} V${y + h} Z` : "";
              return (
                <g key={i}>
                  {d && <path d={d} fill={active === i ? "#0f766e" : "#0d9488"} />}
                  <rect
                    x={PAD.left + i * band}
                    y={PAD.top}
                    width={band}
                    height={plotH}
                    fill="transparent"
                    tabIndex={0}
                    role="button"
                    aria-label={`${label(i)}: ${c} ${unit}`}
                    onMouseEnter={() => setActive(i)}
                    onMouseLeave={() => setActive(null)}
                    onFocus={() => setActive(i)}
                    onBlur={() => setActive(null)}
                    className="outline-none"
                  />
                </g>
              );
            })}
            {data.binEdges.map((e, i) =>
              i % Math.ceil((n + 1) / 6) === 0 || i === n ? (
                <text key={i} x={PAD.left + i * band} y={H - 10} textAnchor="middle" fontSize={10} fill="#94a3b8" className="tabular-nums">
                  {formatEdge(e)}
                </text>
              ) : null
            )}
          </svg>
          {active !== null && (
            <div
              className="pointer-events-none absolute top-0 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 shadow"
              style={{ left: `${((PAD.left + (active + 0.5) * band) / W) * 100}%`, transform: "translateX(-50%)" }}
            >
              <span className="font-medium">{label(active)}</span>: {data.counts[active]} {unit}
            </div>
          )}
        </div>
      )}
      {footnote && <p className="mt-auto pt-2 text-xs text-slate-500">{footnote}</p>}
    </figure>
  );
}
