// src/components/intake/SegmentedControl.tsx
// A group of mutually exclusive buttons (Yes / No / Unknown)
//
// <T extends string> is a generic: the component doesn't care about the option type;
// value and onChange take whatever type the caller passes in, e.g.
//   good with kids: T = "yes" | "no" | "unknown"
//   spayed/neutered: T = "yes" | "no"
// Passing a wrong value (e.g. "maybe") is a TypeScript error

interface Option<T extends string> {
  value: T;
  label: string;
}

interface SegmentedControlProps<T extends string> {
  options: Option<T>[];
  value: T | null; // null = nothing selected yet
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
    // role="radiogroup" tells screen readers this is a single-choice group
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
