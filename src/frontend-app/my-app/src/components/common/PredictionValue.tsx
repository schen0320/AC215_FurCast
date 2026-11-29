// src/components/common/PredictionValue.tsx
// A displayed value + its source badge. Colour reflects STATUS only (ok / stale / error).

import type { SourceInfo } from "@/types/api";
import type { Display, Tone } from "@/lib/predictionDisplay";
import SourceBadge from "@/components/common/SourceBadge";

const TEXT: Record<Tone, string> = {
  value: "text-slate-900",
  muted: "text-slate-500",
  warning: "text-slate-900",
  error: "text-red-700",
};
const SUB: Record<Tone, string> = {
  value: "text-slate-400",
  muted: "text-slate-400",
  warning: "text-amber-700",
  error: "text-red-600",
};

interface Props {
  display: Display;
  sourceInfo?: SourceInfo;
  label: string;
  note?: string;
  size?: "sm" | "lg";
  align?: "left" | "right";
}

export default function PredictionValue({ display, sourceInfo, label, note, size = "sm", align }: Props) {
  return (
    <div data-tone={display.tone}>
      <div className={"flex items-center gap-1 " + (size === "lg" ? "text-3xl font-bold " : "") + TEXT[display.tone]}>
        <span>{display.text}</span>
        {sourceInfo && <SourceBadge info={sourceInfo} label={label} note={note} align={align} />}
      </div>
      {display.sub && <div className={(size === "lg" ? "mt-1 text-sm " : "mt-0.5 text-xs ") + SUB[display.tone]}>{display.sub}</div>}
    </div>
  );
}
