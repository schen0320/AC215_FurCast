// src/components/predictions/PredictionValue.tsx
// Renders a Display (main text + optional secondary line).
// Tone reflects the prediction STATUS only (ok / stale / error), never the value itself.

import type { Display, Tone } from "@/lib/predictionDisplay";

const TEXT_CLASS: Record<Tone, string> = {
  value: "text-slate-900",
  muted: "text-slate-500",
  warning: "text-slate-900",
  error: "text-red-700",
};

const SUB_CLASS: Record<Tone, string> = {
  value: "text-slate-400",
  muted: "text-slate-400",
  warning: "text-amber-700",
  error: "text-red-600",
};

export default function PredictionValue({ display, size = "sm" }: { display: Display; size?: "sm" | "lg" }) {
  return (
    <div data-tone={display.tone}>
      <div
        className={
          (size === "lg" ? "text-3xl font-bold " : "font-medium ") + TEXT_CLASS[display.tone]
        }
      >
        {display.text}
      </div>
      {display.sub && (
        <div className={(size === "lg" ? "mt-1 text-sm " : "mt-0.5 text-xs ") + SUB_CLASS[display.tone]}>
          {display.sub}
        </div>
      )}
    </div>
  );
}
