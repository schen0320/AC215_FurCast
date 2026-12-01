// src/components/intake/StepSection.tsx
// Card shell shared by the 5 steps: numbered circle, title, status badge, collapse arrow, content
// Like the dashboard StatCard: one component reused 5 times with different props

import type { ReactNode } from "react";
import { Check, ChevronDown, ChevronUp, Lock } from "lucide-react";
import type { StepStatus } from "@/types/intake";

interface StepSectionProps {
  step: number;
  title: string;
  status: StepStatus;
  expanded: boolean;
  onToggle: () => void;
  titleExtra?: ReactNode; // e.g. a source badge; rendered outside the toggle button (no nested buttons)
  children: ReactNode;
}

export default function StepSection({
  step,
  title,
  status,
  expanded,
  onToggle,
  titleExtra,
  children,
}: StepSectionProps) {
  const locked = status === "locked";

  return (
    <section
      // id lets the Edit buttons in Review scroll to this step
      id={`intake-step-${step}`}
      className={
        "rounded-xl border px-6 py-5 " +
        (locked ? "border-slate-200 bg-slate-100/70" : "border-slate-200 bg-white shadow-sm")
      }
    >
      {/* ---------- Title row ---------- */}
      {/* Locked steps cannot be expanded, so the button is disabled */}
      {titleExtra ? (
        <div className="flex w-full items-center gap-3">
          <button
            onClick={onToggle}
            disabled={locked}
            aria-expanded={expanded}
            className="flex items-center gap-3 text-left disabled:cursor-not-allowed"
          >
            <StepCircle step={step} status={status} />
            <h2 className={"text-lg font-semibold " + (locked ? "text-slate-500" : "text-slate-900")}>
              {step}. {title}
            </h2>
          </button>
          {titleExtra}
          {/* Second click target for the rest of the row; hidden from assistive tech (the first button is the control) */}
          <button
            type="button"
            onClick={onToggle}
            disabled={locked}
            tabIndex={-1}
            aria-hidden="true"
            className="flex flex-1 items-center gap-3 self-stretch text-left disabled:cursor-not-allowed"
          >
            <StatusBadge status={status} />
            {expanded ? <ChevronUp className="size-4 text-slate-500" /> : <ChevronDown className="size-4 text-slate-400" />}
          </button>
        </div>
      ) : (
        <button
          onClick={onToggle}
          disabled={locked}
          aria-expanded={expanded}
          className="flex w-full items-center gap-3 text-left disabled:cursor-not-allowed"
        >
          <StepCircle step={step} status={status} />
          <h2 className={"text-lg font-semibold " + (locked ? "text-slate-500" : "text-slate-900")}>
            {step}. {title}
          </h2>
          <StatusBadge status={status} />
          {expanded ? (
            <ChevronUp className="size-4 text-slate-500" />
          ) : (
            <ChevronDown className="size-4 text-slate-400" />
          )}
        </button>
      )}

      {/* ---------- Content ---------- */}
      {locked ? (
        <p className="mt-3 flex items-center gap-2 text-sm text-slate-500">
          <Lock className="size-4" />
          Complete step {step - 1} to continue
        </p>
      ) : (
        expanded && <div className="mt-5">{children}</div>
      )}
    </section>
  );
}

// Left circle: ✓ when completed, filled number when active, grey number when locked
function StepCircle({ step, status }: { step: number; status: StepStatus }) {
  if (status === "completed") {
    return (
      <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-teal-100 text-teal-700">
        <Check className="size-4" />
      </span>
    );
  }
  return (
    <span
      className={
        "flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold " +
        (status === "active" ? "bg-teal-600 text-white" : "bg-slate-200 text-slate-500")
      }
    >
      {step}
    </span>
  );
}

// Small badge next to the title (hidden for the active step)
function StatusBadge({ status }: { status: StepStatus }) {
  if (status === "active") return null;
  return (
    <span
      className={
        "rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide " +
        (status === "completed" ? "bg-teal-100 text-teal-800" : "bg-slate-200 text-slate-500")
      }
    >
      {status === "completed" ? "Completed" : "Locked"}
    </span>
  );
}
