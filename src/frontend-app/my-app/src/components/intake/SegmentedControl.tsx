// src/components/intake/SegmentedControl.tsx
// 一组互斥按钮（Yes / No / Unknown），原型里用了 4 次
//
// <T extends string> 是“泛型”：这个组件不关心选项具体是什么类型，
// 用的时候传进来什么，value 和 onChange 就自动是什么类型
//   亲和度：T = "yes" | "no" | "unknown"
//   绝育：  T = "yes" | "no"
// 传错值（比如 "maybe"）TypeScript 会直接报错

interface Option<T extends string> {
  value: T;
  label: string;
}

interface SegmentedControlProps<T extends string> {
  options: Option<T>[];
  value: T | null; // null = 还没选
  onChange: (value: T) => void;
  ariaLabel: string;
}

export default function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
}: SegmentedControlProps<T>) {
  return (
    // role="radiogroup"：告诉屏幕阅读器这是一组单选
    <div role="radiogroup" aria-label={ariaLabel} className="flex rounded-lg border border-slate-200 bg-white p-1">
      {options.map((opt) => {
        const selected = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(opt.value)}
            className={
              "flex-1 rounded-md border px-3 py-1.5 text-sm font-medium transition " +
              (selected
                ? "border-teal-500 bg-teal-50 text-teal-800"
                : "border-transparent text-slate-600 hover:bg-slate-50")
            }
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
