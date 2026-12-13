// src/components/common/SourceBadge.tsx
// Small ⓘ badge next to a value. Hover, focus or click shows where the value came from
// (source type, model + version, computed time, training population, rule id).
// Keyboard: Tab to focus, Enter/Space toggles, Escape closes.

import { useId, useState } from "react";
import { Info } from "lucide-react";
import type { SourceInfo } from "@/types/api";
import { formatTimestamp } from "@/lib/format";
import { POPULATION_LABELS, SOURCE_LABELS } from "@/lib/sourceLabels";

interface SourceBadgeProps {
  info: SourceInfo;
  label: string; // what the value is, for the aria-label ("Source of adoption probability")
  note?: string; // extra explanation shown in the popover
  align?: "left" | "right";
}

export default function SourceBadge({ info, label, note, align = "left" }: SourceBadgeProps) {
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const id = useId();
  const show = open || pinned;

  return (
    <span
      className="relative inline-flex align-middle"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        aria-label={`Source of ${label}: ${SOURCE_LABELS[info.source]}`}
        aria-expanded={show}
        aria-describedby={show ? id : undefined}
        onClick={(e) => {
          e.stopPropagation(); // don't trigger row clicks
          setPinned((p) => !p);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => {
          setOpen(false);
          setPinned(false);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setOpen(false);
            setPinned(false);
          }
        }}
        data-source={info.source}
        className="rounded-full p-0.5 text-slate-400 hover:text-teal-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
      >
        <Info className="size-3.5" />
      </button>
      {show && (
        <span
          id={id}
          role="tooltip"
          className={
            "absolute top-full z-30 mt-1 w-64 rounded-lg border border-slate-200 bg-white p-3 text-left text-xs font-normal normal-case tracking-normal text-slate-600 shadow-lg " +
            (align === "right" ? "right-0" : "left-0")
          }
        >
          <span className="block font-semibold text-slate-800">{SOURCE_LABELS[info.source]}</span>
          {info.model && (
            <span className="mt-1 block">
              Model: <code>{info.model}</code>
              {info.modelVersion && <> ({info.modelVersion})</>}
            </span>
          )}
          {info.population && <span className="mt-1 block">Trained on: {POPULATION_LABELS[info.population]}</span>}
          {info.ruleId && (
            <span className="mt-1 block">
              Rule: <code>{info.ruleId}</code>
            </span>
          )}
          {info.basedOn && <span className="mt-1 block">Based on: {info.basedOn}</span>}
          {info.source === "model" && (
            <span className="mt-1 block">Computed: {info.computedAt ? formatTimestamp(info.computedAt) : "not yet"}</span>
          )}
          {note && <span className="mt-2 block border-t border-slate-100 pt-2">{note}</span>}
        </span>
      )}
    </span>
  );
}
