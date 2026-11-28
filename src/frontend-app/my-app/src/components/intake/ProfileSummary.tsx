// src/components/intake/ProfileSummary.tsx
// Right-hand summary: name, key intake fields and step progress (all derived from the draft).

import { Check, PawPrint } from "lucide-react";
import type { IntakeDraft, StepStatus } from "@/types/intake";
import { INTAKE_STEPS, ageToDays } from "@/lib/intake";
import { formatAgeDays } from "@/lib/format";

interface Props {
  draft: IntakeDraft;
  stepStatus: (step: number) => StepStatus;
}

export default function ProfileSummary({ draft, stepStatus }: Props) {
  const r = draft.record;
  const name = r.name.trim();
  const age = ageToDays(r.ageValue, r.ageUnit);
  const line = [r.species, r.breedAtIntake.trim(), r.sexAtIntake].filter(Boolean).join(" • ");

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="font-semibold text-slate-900">Profile Summary</h2>
      <div className="mt-4 flex aspect-[4/3] w-full items-center justify-center rounded-lg bg-slate-100 text-slate-300">
        <PawPrint className="size-10" />
      </div>
      <div className="mt-4 text-lg font-bold text-slate-900">{name || <span className="text-slate-400">Unnamed friend</span>}</div>
      <div className="mt-1 space-y-0.5 text-sm text-slate-500">
        <div>{line || "Species not set"}</div>
        {r.colorAtIntake.trim() && <div>{r.colorAtIntake.trim()}</div>}
        {age !== null && Number.isFinite(age) && age >= 0 && <div>Age {formatAgeDays(age)}</div>}
      </div>

      <ul className="mt-5 space-y-2.5">
        {INTAKE_STEPS.map(({ step, summaryLabel }) => {
          const status = stepStatus(step);
          return (
            <li key={step} className="flex items-center gap-2 text-sm">
              {status === "completed" ? (
                <Check className="size-4 text-teal-600" />
              ) : (
                <span className="flex size-4 items-center justify-center">
                  <span className={"size-2.5 rounded-full " + (status === "active" ? "bg-teal-600 ring-4 ring-teal-100" : "bg-slate-300")} />
                </span>
              )}
              <span className={status === "active" ? "font-semibold text-teal-800" : status === "completed" ? "text-slate-600" : "text-slate-400"}>
                {summaryLabel}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
