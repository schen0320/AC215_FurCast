// src/components/intake/StepSection.tsx
// 5 个步骤共用的卡片外壳：圆圈编号 + 标题 + 状态标签 + 折叠箭头 + 内容
// 和 Dashboard 的 StatCard 一样：一个组件，传不同参数复用 5 次

import type { ReactNode } from "react";
import { Check, ChevronDown, ChevronUp, Lock } from "lucide-react";
import type { StepStatus } from "@/types/intake";

interface StepSectionProps {
  step: number;
  title: string;
  status: StepStatus;
  expanded: boolean;
  onToggle: () => void;
  children: ReactNode;
}

export default function StepSection({
  step,
  title,
  status,
  expanded,
  onToggle,
  children,
}: StepSectionProps) {
  const locked = status === "locked";

  return (
    <section
      // id 让 Review 里的 Edit 按钮能滚动到这一步
      id={`intake-step-${step}`}
      className={
        "rounded-xl border px-6 py-5 " +
        (locked ? "border-slate-200 bg-slate-100/70" : "border-slate-200 bg-white shadow-sm")
      }
    >
      {/* ---------- 标题行 ---------- */}
      {/* 锁定的步骤不能展开，所以按钮禁用 */}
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

      {/* ---------- 内容 ---------- */}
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

// 左边的圆圈：完成显示 ✓，进行中实心数字，锁定灰色数字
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

// 标题旁的小标签：进行中不显示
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
