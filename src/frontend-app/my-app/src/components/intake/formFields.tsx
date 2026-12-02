// src/components/intake/formFields.tsx
// Small reusable form parts: field label and the shared input style

import { useEffect, useId, useRef, useState, type ComponentProps, type KeyboardEvent, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";

// Style shared by all inputs, selects and textareas
export const inputClass =
  "w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none " +
  "placeholder:text-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20";

interface FieldProps {
  label: ReactNode; // text, optionally followed by a source badge
  error?: string; // shown below the input when present
  children: ReactNode;
}

// Label + input + error message
export function Field({ label, error, children }: FieldProps) {
  return (
    <label className="block">
      <span className="mb-1.5 flex items-center gap-1 text-sm font-medium text-slate-700">{label}</span>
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

// Select with its own arrow, inset from the right edge (the native arrow sits against the border)
export function Select({ className = "", wrapperClassName = "", ...props }: ComponentProps<"select"> & { wrapperClassName?: string }) {
  return (
    <div className={"relative " + wrapperClassName}>
      <select {...props} className={inputClass + " appearance-none pr-9 " + className} />
      <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
    </div>
  );
}

interface ComboboxProps {
  value: string;
  onChange: (value: string) => void;
  options: readonly string[];
  placeholder?: string;
  maxLength?: number;
}

// Text input with a searchable, scrollable option list. Typing filters the list (matches at the
// start of a word first); any typed text is kept even when it matches no option.
export function Combobox({ value, onChange, options, placeholder, maxLength }: ComboboxProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState<string | null>(null); // null = show every option
  const [active, setActive] = useState(-1);
  const listRef = useRef<HTMLUListElement>(null);
  const listId = useId();

  const q = query?.trim().toLowerCase() ?? "";
  const matches = q
    ? options
        .filter((o) => o.toLowerCase().includes(q))
        .sort((a, b) => Number(wordStart(b, q)) - Number(wordStart(a, q)))
    : options;

  useEffect(() => {
    if (open && active >= 0) listRef.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  function choose(option: string) {
    onChange(option);
    setOpen(false);
    setQuery(null);
    setActive(-1);
  }

  function openList() {
    setOpen(true);
    setQuery(null);
    setActive(Math.max(0, options.indexOf(value)));
  }

  function onKeyDown(ev: KeyboardEvent<HTMLInputElement>) {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      if (!open) return openList();
      const step = ev.key === "ArrowDown" ? 1 : -1;
      setActive((i) => Math.min(matches.length - 1, Math.max(0, i + step)));
    } else if (ev.key === "Enter" && open && active >= 0 && matches[active]) {
      ev.preventDefault();
      choose(matches[active]);
    } else if (ev.key === "Escape" && open) {
      ev.preventDefault();
      setOpen(false);
    }
  }

  return (
    <div className="relative">
      <input
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
        value={value}
        onChange={(ev) => {
          onChange(ev.target.value);
          setQuery(ev.target.value);
          setOpen(true);
          setActive(ev.target.value.trim() ? 0 : -1);
        }}
        onFocus={openList}
        onClick={() => !open && openList()}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        maxLength={maxLength}
        autoComplete="off"
        className={inputClass + " pr-9"}
      />
      <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-3 top-[1.15rem] size-4 -translate-y-1/2 text-slate-400" />
      {open && (
        <ul
          ref={listRef}
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-60 w-full overflow-y-auto overscroll-contain rounded-lg border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {matches.length === 0 ? (
            <li className="px-3 py-2 text-slate-500">No match. “{value.trim()}” will be used as typed.</li>
          ) : (
            matches.map((option, i) => (
              <li
                key={option}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={option === value}
                // mousedown keeps focus in the input, so blur does not close the list first
                onMouseDown={(ev) => {
                  ev.preventDefault();
                  choose(option);
                }}
                onMouseEnter={() => setActive(i)}
                className={
                  "cursor-pointer px-3 py-1.5 " +
                  (i === active ? "bg-teal-50 text-teal-900 " : "text-slate-800 ") +
                  (option === value ? "font-medium" : "")
                }
              >
                {option}
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}

const wordStart = (option: string, q: string) => option.toLowerCase().split(/[\s-]+/).some((w) => w.startsWith(q));
