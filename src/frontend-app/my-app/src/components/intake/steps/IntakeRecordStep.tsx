// src/components/intake/steps/IntakeRecordStep.tsx
// Step 1: the fields that go to the Austin models (PredictionInput, contract §4.2).
// Rules come from src/api/validation.ts (same validator as the mock BFF).
// Dropdown values come from the fitted preprocessor (src/lib/austinVocabulary.ts);
// breed and color are free text with suggestions.

import { useState, type Dispatch } from "react";
import { Check } from "lucide-react";
import type { IntakeDraft, IntakeRecordForm } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { ageToDays, validateRecordForm } from "@/lib/intake";
import { todayInChicago } from "@/lib/chicagoDate";
import {
  BREEDS_AT_INTAKE,
  COLORS_AT_INTAKE,
  INTAKE_CONDITIONS,
  INTAKE_TYPES,
  SEXES_AT_INTAKE,
} from "@/lib/austinVocabulary";
import { Field, inputClass } from "@/components/intake/formFields";

interface Props {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function IntakeRecordStep({ draft, dispatch }: Props) {
  const r = draft.record;
  const [submitted, setSubmitted] = useState(false);
  const update = (patch: Partial<IntakeRecordForm>) => dispatch({ type: "record/update", patch });
  const locked = draft.registeredAnimalId !== null;

  const errors = validateRecordForm(r);
  const shown = submitted ? errors : {};
  const isValid = Object.keys(errors).length === 0;
  const ageDays = ageToDays(r.ageValue, r.ageUnit);
  const err = (k: keyof IntakeRecordForm) => (shown[k] ? " border-red-400" : "");

  return (
    <fieldset disabled={locked} className="space-y-5">
      <p className="text-sm text-slate-500">
        These fields are sent to the Austin models (30-day adoption probability and remaining stay). Leave a field
        blank if it is unknown — do not guess.
      </p>

      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Name *" error={shown.name}>
          <input value={r.name} onChange={(e) => update({ name: e.target.value })} placeholder="e.g. Luna" className={inputClass + err("name")} />
        </Field>
        <Field label="Intake date * (America/Chicago)" error={shown.intakeDate}>
          <input
            type="date"
            value={r.intakeDate}
            max={todayInChicago()}
            onChange={(e) => update({ intakeDate: e.target.value })}
            className={inputClass + err("intakeDate")}
          />
        </Field>

        <Field label="Species *" error={shown.species}>
          <select value={r.species} onChange={(e) => update({ species: e.target.value as IntakeRecordForm["species"] })} className={inputClass + err("species")}>
            <option value="">Select…</option>
            <option value="Dog">Dog</option>
            <option value="Cat">Cat</option>
          </select>
        </Field>
        <Field label="Sex at intake" error={shown.sexAtIntake}>
          <select value={r.sexAtIntake} onChange={(e) => update({ sexAtIntake: e.target.value as IntakeRecordForm["sexAtIntake"] })} className={inputClass + err("sexAtIntake")}>
            <option value="">Not recorded</option>
            {SEXES_AT_INTAKE.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Intake type" error={shown.intakeType}>
          <select value={r.intakeType} onChange={(e) => update({ intakeType: e.target.value })} className={inputClass + err("intakeType")}>
            <option value="">Unknown</option>
            {INTAKE_TYPES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Intake condition" error={shown.intakeCondition}>
          <select value={r.intakeCondition} onChange={(e) => update({ intakeCondition: e.target.value })} className={inputClass + err("intakeCondition")}>
            <option value="">Unknown</option>
            {INTAKE_CONDITIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Breed at intake (as recorded by staff)" error={shown.breedAtIntake}>
          <input list="austin-breeds" value={r.breedAtIntake} onChange={(e) => update({ breedAtIntake: e.target.value })} placeholder="e.g. Domestic Shorthair" maxLength={100} className={inputClass + err("breedAtIntake")} />
          <datalist id="austin-breeds">
            {BREEDS_AT_INTAKE.map((b) => (
              <option key={b} value={b} />
            ))}
          </datalist>
        </Field>
        <Field label="Color at intake" error={shown.colorAtIntake}>
          <input list="austin-colors" value={r.colorAtIntake} onChange={(e) => update({ colorAtIntake: e.target.value })} placeholder="e.g. Brown Tabby" maxLength={100} className={inputClass + err("colorAtIntake")} />
          <datalist id="austin-colors">
            {COLORS_AT_INTAKE.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </Field>

        <Field label="Approximate age at intake" error={shown.ageValue}>
          <div className="flex gap-2">
            <input
              inputMode="decimal"
              value={r.ageValue}
              onChange={(e) => update({ ageValue: e.target.value })}
              placeholder="Unknown"
              className={inputClass + err("ageValue")}
            />
            <select value={r.ageUnit} onChange={(e) => update({ ageUnit: e.target.value as IntakeRecordForm["ageUnit"] })} aria-label="Age unit" className={inputClass + " w-32"}>
              <option value="years">years</option>
              <option value="months">months</option>
              <option value="days">days</option>
            </select>
          </div>
          {ageDays !== null && Number.isFinite(ageDays) && ageDays >= 0 && (
            <span className="mt-1 block text-xs text-slate-500">Sent to the model as {ageDays} days.</span>
          )}
        </Field>
      </div>

      <p className="text-xs text-slate-400">
        Breed and color suggestions are the values the Austin model was trained on; other text is accepted but the
        model treats it as an uncommon value. The photo-based breed classifier is not used to fill this field.
      </p>

      {!locked && (
        <div>
          <button
            type="button"
            onClick={() => {
              setSubmitted(true);
              if (isValid) dispatch({ type: "step/complete", step: 1 });
            }}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
          >
            <Check className="size-4" /> Continue
          </button>
          {submitted && !isValid && <p className="mt-3 text-sm text-red-600">Please fix the highlighted fields above.</p>}
        </div>
      )}
    </fieldset>
  );
}
