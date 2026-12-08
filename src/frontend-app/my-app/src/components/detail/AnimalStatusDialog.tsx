// src/components/detail/AnimalStatusDialog.tsx
// Dialogs opened from the detail panel: "Record outcome" (the animal left the shelter; closes the
// record), "Change outcome" (a past animal: correct the recorded outcome or date) and "Put on
// hold" (still in care, temporarily not open for adoption). Reverting an exit is a button next to
// the name in the detail panel.

import { useEffect, useRef, useState, type FormEvent } from "react";
import { LoaderCircle, X } from "lucide-react";
import type { Animal, AnimalUpdate, ExitReason, HoldReason } from "@/types/api";
import { EXIT_REASON_LABELS, HOLD_REASON_LABELS } from "@/lib/animalStatus";
import { todayInChicago } from "@/lib/chicagoDate";
import { Field, Select, inputClass } from "@/components/intake/formFields";

interface Props {
  mode: "outcome" | "editOutcome" | "hold";
  animal: Animal;
  onSubmit: (body: AnimalUpdate) => Promise<void>; // throws to keep the dialog open with the error
  onClose: () => void;
}

export default function AnimalStatusDialog({ mode, animal, onSubmit, onClose }: Props) {
  const today = todayInChicago();
  const editing = mode === "editOutcome";
  // Changing an outcome starts from the recorded one
  const [exitReason, setExitReason] = useState<ExitReason>((editing && animal.exitReason) || "adopted");
  const [exitDate, setExitDate] = useState((editing && animal.exitDate) || today);
  const [holdReason, setHoldReason] = useState<HoldReason>("medical");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const outcome = mode !== "hold";

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit(outcome ? { status: "exited", exitReason, exitDate } : { hold: { reason: holdReason, note: note.trim() || null } });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onClick={onClose}>
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby="status-dialog-title"
        onClick={(e) => e.stopPropagation()}
        onSubmit={handleSubmit}
        className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl"
      >
        <div className="flex items-start justify-between">
          <h2 id="status-dialog-title" className="text-lg font-semibold text-slate-900">
            {editing ? `Change outcome for ${animal.name}` : outcome ? `Record outcome for ${animal.name}` : `Put ${animal.name} on hold`}
          </h2>
          <button ref={closeRef} type="button" onClick={onClose} aria-label="Close" className="rounded-full p-1.5 text-slate-500 hover:bg-slate-100">
            <X className="size-5" />
          </button>
        </div>
        <p className="mt-1 text-sm text-slate-500">
          {editing
            ? "Correct the recorded outcome or date."
            : outcome
              ? "The animal leaves the dashboard and moves to Past animals. You can change or revert it later from Past animals."
              : "The animal stays in care but is not counted as available and gets no promotion suggestions. Predictions keep updating daily."}
        </p>

        <div className="mt-5 flex flex-col gap-4">
          {outcome ? (
            <>
              <Field label="Outcome">
                <Select value={exitReason} onChange={(e) => setExitReason(e.target.value as ExitReason)}>
                  {Object.entries(EXIT_REASON_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Date">
                <input type="date" required value={exitDate} min={animal.intakeDate} max={today} onChange={(e) => setExitDate(e.target.value)} className={inputClass} />
              </Field>
            </>
          ) : (
            <>
              <Field label="Reason">
                <Select value={holdReason} onChange={(e) => setHoldReason(e.target.value as HoldReason)}>
                  {Object.entries(HOLD_REASON_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Note (optional)">
                <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={600} rows={3} className={inputClass} />
              </Field>
            </>
          )}
        </div>

        {error && (
          <p role="alert" className="mt-3 text-sm text-red-600">
            {error}
          </p>
        )}
        <div className="mt-6 flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy || (outcome && !exitDate)}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {busy && <LoaderCircle className="size-4 animate-spin" />}
            {editing ? "Save outcome" : outcome ? "Record outcome" : "Put on hold"}
          </button>
        </div>
      </form>
    </div>
  );
}
