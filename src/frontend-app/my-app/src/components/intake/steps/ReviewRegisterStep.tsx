// src/components/intake/steps/ReviewRegisterStep.tsx
// Step 4: read-only summary, then POST /animals. After registration shows the first
// predictions returned by the server.

import { useState, type ReactNode } from "react";
import { CircleCheck, LoaderCircle, Pencil, Send } from "lucide-react";
import type { Animal } from "@/api/types";
import type { IntakeDraft } from "@/types/intake";
import { VACCINATION_LABELS, YES_NO_UNKNOWN_LABELS, formToIntakeRecord, validateRecordForm } from "@/lib/intake";
import { daysBetween, monthOf, todayInChicago } from "@/lib/chicagoDate";
import { formatAgeDays, formatShortDate } from "@/lib/format";
import { displayAdoption, displayRemaining } from "@/lib/predictionDisplay";
import PredictionValue from "@/components/predictions/PredictionValue";

interface Props {
  draft: IntakeDraft;
  registered: Animal | null;
  onEditStep: (step: number) => void;
  onRegister: () => Promise<string | null>;
}

export default function ReviewRegisterStep({ draft, registered, onEditStep, onRegister }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (registered) {
    return (
      <div className="rounded-xl bg-teal-50 px-6 py-6">
        <div className="flex items-center gap-3">
          <CircleCheck className="size-8 text-teal-600" />
          <div>
            <h3 className="text-lg font-semibold text-slate-900">{registered.name} is registered</h3>
            <p className="text-sm text-slate-600">
              ID {registered.animal_id} • day {registered.days_in_shelter} in shelter. Add photos below.
            </p>
          </div>
        </div>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <div className="rounded-lg bg-white p-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Adoption in next 30 days</div>
            <div className="mt-1">
              <PredictionValue display={displayAdoption(registered.predictions.adoption_30d, registered.days_in_shelter)} />
            </div>
          </div>
          <div className="rounded-lg bg-white p-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Median remaining stay (any exit)</div>
            <div className="mt-1">
              <PredictionValue display={displayRemaining(registered.predictions.remaining_stay, registered.days_in_shelter)} />
            </div>
          </div>
        </div>
      </div>
    );
  }

  const r = draft.record;
  const p = draft.profile;
  const errors = validateRecordForm(r);
  const valid = Object.keys(errors).length === 0;
  const intake = formToIntakeRecord(r);
  const today = todayInChicago();
  const d = valid ? daysBetween(r.intakeDate, today) : null;

  async function handleRegister() {
    setBusy(true);
    setError(null);
    const err = await onRegister();
    setError(err);
    setBusy(false);
  }

  const unknown = <span className="text-slate-400">Unknown</span>;

  return (
    <div className="space-y-4">
      <ReviewBlock title="Intake record (model inputs)" onEdit={() => onEditStep(1)}>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
          <Item label="Name">{r.name || unknown}</Item>
          <Item label="Intake date">{r.intakeDate ? formatShortDate(r.intakeDate) : unknown}</Item>
          <Item label="Species">{intake.species || unknown}</Item>
          <Item label="Sex at intake">{intake.sex_at_intake ?? unknown}</Item>
          <Item label="Intake type">{intake.intake_type ?? unknown}</Item>
          <Item label="Intake condition">{intake.intake_condition ?? unknown}</Item>
          <Item label="Breed at intake">{intake.breed_at_intake ?? unknown}</Item>
          <Item label="Color at intake">{intake.color_at_intake ?? unknown}</Item>
          <Item label="Age at intake">{intake.age_days_approx === null ? unknown : formatAgeDays(intake.age_days_approx)}</Item>
          {valid && (
            <Item label="Derived by server">
              intake_month {monthOf(r.intakeDate)}, days_in_shelter {d}
              {d !== null && d > 60 && <span className="block text-xs text-amber-700">Over 60 days: the Austin models will not be called.</span>}
            </Item>
          )}
        </dl>
      </ReviewBlock>

      <ReviewBlock title="Profile details" onEdit={() => onEditStep(2)}>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
          <Item label="Spayed / Neutered">{p.spayedNeutered === null ? "—" : p.spayedNeutered ? "Yes" : "No"}</Item>
          <Item label="Vaccination">{VACCINATION_LABELS[p.vaccination]}</Item>
          <Item label="Good with kids">{YES_NO_UNKNOWN_LABELS[p.goodWithKids]}</Item>
          <Item label="Good with dogs">{YES_NO_UNKNOWN_LABELS[p.goodWithDogs]}</Item>
          <Item label="Good with cats">{YES_NO_UNKNOWN_LABELS[p.goodWithCats]}</Item>
          <Item label="Special needs">{p.specialNeeds.trim() || "—"}</Item>
        </dl>
      </ReviewBlock>

      <ReviewBlock title="Description" onEdit={() => onEditStep(3)}>
        <p className="whitespace-pre-line text-sm text-slate-700">{draft.description.trim() || "—"}</p>
      </ReviewBlock>

      <div className="flex flex-wrap items-center gap-3 pt-1">
        <button
          type="button"
          onClick={handleRegister}
          disabled={busy || !valid}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {busy ? <LoaderCircle className="size-4 animate-spin" /> : <Send className="size-4" />}
          {busy ? "Registering and scoring…" : "Register intake"}
        </button>
        {!valid && <span className="text-sm text-red-600">Fix the intake record first.</span>}
      </div>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
    </div>
  );
}

function ReviewBlock({ title, onEdit, children }: { title: string; onEdit: () => void; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
        <button type="button" onClick={onEdit} className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">
          <Pencil className="size-3" /> Edit
        </button>
      </div>
      {children}
    </div>
  );
}

function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="mt-0.5 text-sm text-slate-800">{children}</dd>
    </div>
  );
}
