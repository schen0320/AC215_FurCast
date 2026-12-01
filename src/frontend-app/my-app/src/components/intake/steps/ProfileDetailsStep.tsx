// src/components/intake/steps/ProfileDetailsStep.tsx
// Step 3: staff fill in the profile; the button drafts a description and moves to step 4
// Adds the PredictionInput fields: intake type / intake condition / sex at intake
// (values from the Cox preprocessor categories; spayed/neutered is stored separately and not sent to the model)

import { useState, type Dispatch } from "react";
import { Check, LoaderCircle } from "lucide-react";
import type { IntakeDraft, ProfileDetails, VaccinationStatus, YesNoUnknown } from "@/types/intake";
import type { SexAtIntake } from "@/types/api";
import type { IntakeAction } from "@/lib/intakeReducer";
import { VACCINATION_LABELS, draftAgeGroup } from "@/lib/intake";
import { todayInChicago } from "@/lib/chicagoDate";
import { INTAKE_CONDITIONS, INTAKE_TYPES, SEXES_AT_INTAKE } from "@/config/austinVocabulary";
import { descriptionSnapshot } from "@/lib/descriptionDraft";
import { generateDescription } from "@/services/intakeAi";
import { Field, FieldGroup, Select, inputClass } from "@/components/intake/formFields";
import SegmentedControl from "@/components/intake/SegmentedControl";

const YES_NO_UNKNOWN: { value: YesNoUnknown; label: string }[] = [
  { value: "yes", label: "Yes" },
  { value: "no", label: "No" },
  { value: "unknown", label: "Unknown" },
];

const YES_NO: { value: "yes" | "no"; label: string }[] = [
  { value: "yes", label: "Yes" },
  { value: "no", label: "No" },
];

interface ProfileDetailsStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function ProfileDetailsStep({ draft, dispatch }: ProfileDetailsStepProps) {
  const p = draft.profile;
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const today = todayInChicago();

  const update = (patch: Partial<ProfileDetails>) => dispatch({ type: "profile/update", patch });

  const errors = {
    name: !p.name.trim() ? "Name is required." : p.name.length > 100 ? "Use at most 100 characters." : undefined,
    intakeDate: !p.intakeDate ? "Intake date is required." : p.intakeDate > today ? "Intake date can't be in the future." : undefined,
  };
  const isValid = !errors.name && !errors.intakeDate;
  const nameError = submitted ? errors.name : undefined;
  const dateError = submitted ? errors.intakeDate : undefined;

  async function handleSaveAndGenerate() {
    setSubmitted(true);
    if (!isValid) return;
    // Returning to this step must not replace any draft or staff-edited description.
    if (draft.editingAnimalId || draft.description.trim()) {
      dispatch({ type: "step/complete", step: 3 });
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const result = await generateDescription({ profile: p, attributes: draft.attributes, ageGroup: draftAgeGroup(draft) });
      dispatch({ type: "description/generated", result, snapshot: descriptionSnapshot(draft), openNext: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create a description draft.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
    <fieldset disabled={loading} className="space-y-5">
      <Field label="Name" error={nameError}>
        <input value={p.name} onChange={(e) => update({ name: e.target.value })} placeholder="e.g. Luna" maxLength={100} className={inputClass + (nameError ? " border-red-400" : "")} />
      </Field>

      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Sex at intake">
          <Select value={p.sexAtIntake} onChange={(e) => update({ sexAtIntake: e.target.value as SexAtIntake | "" })}>
            <option value="">Not recorded</option>
            {SEXES_AT_INTAKE.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Intake Date" error={dateError}>
          <input type="date" value={p.intakeDate} max={today} onChange={(e) => update({ intakeDate: e.target.value })} className={inputClass + (dateError ? " border-red-400" : "")} />
        </Field>

        <Field label="Intake type">
          <Select value={p.intakeType} onChange={(e) => update({ intakeType: e.target.value })}>
            <option value="">Unknown</option>
            {INTAKE_TYPES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Intake condition">
          <Select value={p.intakeCondition} onChange={(e) => update({ intakeCondition: e.target.value })}>
            <option value="">Unknown</option>
            {INTAKE_CONDITIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Select>
        </Field>

        <FieldGroup label="Spayed / Neutered">
          <SegmentedControl
            ariaLabel="Spayed or neutered"
            options={YES_NO}
            value={p.spayedNeutered === null ? null : p.spayedNeutered ? "yes" : "no"}
            onChange={(v) => update({ spayedNeutered: v === "yes" })}
          />
        </FieldGroup>
        <Field label="Vaccination Status">
          <Select value={p.vaccination} onChange={(e) => update({ vaccination: e.target.value as VaccinationStatus })}>
            {Object.entries(VACCINATION_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <p className="-mt-2 text-xs text-slate-400">
        Sex, intake type, intake condition, intake date, species, breed, color and age are inputs to the Austin models. Leave
        unknown values as “Unknown”. Spayed/neutered and the fields below are for the profile only.
      </p>

      <FieldGroup label="Good with Kids">
        <SegmentedControl ariaLabel="Good with kids" options={YES_NO_UNKNOWN} value={p.goodWithKids} onChange={(v) => update({ goodWithKids: v })} />
      </FieldGroup>
      <FieldGroup label="Good with Dogs">
        <SegmentedControl ariaLabel="Good with dogs" options={YES_NO_UNKNOWN} value={p.goodWithDogs} onChange={(v) => update({ goodWithDogs: v })} />
      </FieldGroup>
      <FieldGroup label="Good with Cats">
        <SegmentedControl ariaLabel="Good with cats" options={YES_NO_UNKNOWN} value={p.goodWithCats} onChange={(v) => update({ goodWithCats: v })} />
      </FieldGroup>

      <Field label="Special Needs">
        <input value={p.specialNeeds} onChange={(e) => update({ specialNeeds: e.target.value })} placeholder="None observed" className={inputClass} />
      </Field>
      <Field label="Behavior Notes">
        <textarea
          value={p.behaviorNotes}
          onChange={(e) => update({ behaviorNotes: e.target.value })}
          rows={3}
          placeholder="Temperament, energy level, training, anything adopters should know"
          className={inputClass + " resize-y"}
        />
      </Field>

    </fieldset>
      <div className="mt-5 flex flex-wrap items-start gap-3">
        <button
          type="button"
          onClick={handleSaveAndGenerate}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {loading ? <LoaderCircle className="size-4 animate-spin" /> : <Check className="size-4" />}
          {loading ? "Drafting description..." : draft.editingAnimalId || draft.description.trim() ? "Continue to description" : "Save & draft description"}
        </button>
      </div>
      {submitted && !isValid && <p className="mt-3 text-sm text-red-600">Please fix the highlighted fields above.</p>}
      {error && <div role="alert" className="mt-3 text-sm text-red-600">{error} <button type="button" className="underline" onClick={() => dispatch({type: "step/complete", step: 3})}>Write description myself</button></div>}
    </div>
  );
}
