// src/components/dashboard/StatCard.tsx
// One number card; the same component with different icon / label / value props

import type { LucideIcon } from "lucide-react";

interface StatCardProps {
  icon: LucideIcon;
  label: string;
  value: number | null; // null = loading or unavailable
}

export default function StatCard({ icon: Icon, label, value }: StatCardProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5">
      {/* h-10 fixes the label height so numbers line up when labels wrap to two lines */}
      <div className="flex h-10 items-start gap-2 text-sm text-slate-500">
        <Icon className="mt-0.5 size-4 shrink-0" />
        <span className="leading-snug">{label}</span>
      </div>
      <div className="mt-3 text-4xl font-bold text-slate-900">{value ?? "–"}</div>
    </div>
  );
}
