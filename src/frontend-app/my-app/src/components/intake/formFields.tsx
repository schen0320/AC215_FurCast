// src/components/intake/formFields.tsx
// 表单里重复用到的小零件：字段标签、统一的输入框样式

import type { ReactNode } from "react";

// 所有输入框、下拉框、文本框共用的样式
export const inputClass =
  "w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none " +
  "placeholder:text-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20";

interface FieldProps {
  label: string;
  error?: string; // 有错误时显示在下面
  children: ReactNode;
}

// 标签 + 输入框 + 错误提示 的组合
export function Field({ label, error, children }: FieldProps) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  );
}

// 用 div 而不是 label 的版本：给 SegmentedControl 这类“一组按钮”用
// （label 里放多个按钮，点哪里都会触发第一个按钮，所以不能用 label）
export function FieldGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <span className="mb-1.5 block text-sm font-medium text-slate-700">{label}</span>
      {children}
    </div>
  );
}
