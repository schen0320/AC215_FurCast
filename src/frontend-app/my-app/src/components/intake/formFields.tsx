// src/components/intake/formFields.tsx
// Small reusable form parts: field label and the shared input style

import type { ReactNode } from "react";

// Style shared by all inputs, selects and textareas
export const inputClass =
  "w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none " +
  "placeholder:text-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20";

interface FieldProps {
  label: string;
  error?: string; // shown below the input when present
  children: ReactNode;
}

// Label + input + error message
export function Field({ label, error, children }: FieldProps) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  );
}

// Variant using a div instead of a label, for groups of buttons such as SegmentedControl
// (inside a label, clicking anywhere would trigger the first button)
export function FieldGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <span className="mb-1.5 block text-sm font-medium text-slate-700">{label}</span>
      {children}
    </div>
  );
}
