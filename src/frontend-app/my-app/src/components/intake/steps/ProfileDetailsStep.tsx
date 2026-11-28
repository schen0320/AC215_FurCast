// src/components/intake/steps/ProfileDetailsStep.tsx
// Step 2: profile fields kept from the prototype. Optional, never sent to a model
// (which of them the backend stores is TBD, contract §4.4).

import type { Dispatch } from "react";
import { Check } from "lucide-react";
import type { IntakeDraft, ProfileDetails } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { VACCINATION_LABELS, draftDescriptionFromTemplate } from "@/lib/intake";
import { Field, FieldGroup, inputClass } from "@/components/intake/formFields";
import SegmentedControl from "@/components/intake/SegmentedControl";

type YNU = ProfileDetails["goodWithKids"];
const YES_NO_UNKNOWN: { value: YNU; label: string }[] = [
  { value: "yes", label: "Yes" },
  { value: "no", label: "No" },
  { value: "unknown", label: "Unknown" },
];
const YES_NO: { value: "yes" | "no"; label: string }[] = [
  { value: "yes", label: "Yes" },
  { value: "no", label: "No" },
];

export default function ProfileDetailsStep({ draft, dispatch }: { draft: IntakeDraft; dispatch: Dispatch<IntakeAction> }) {
  const p = draft.profile;
  const update = (patch: Partial<ProfileDetails>) => dispatch({ type: "profile/update", patch });
  const locked = draft.registeredAnimalId !== null;

  function handleContinue() {
    // Pre-fill the description from the template the first time only
    if (!draft.description.trim()) {
      dispatch({ type: "description/set", text: draftDescriptionFromTemplate(draft), fromTemplate: true });
    }
    dispatch({ type: "step/complete", step: 2 });
  }

  return (
    <fieldset disabled={locked} className="space-y-5">
      <p className="text-sm text-slate-500">Optional. These details are for the adoption profile and are not used by any model.</p>
      <div className="grid gap-5 sm:grid-cols-2">
        <FieldGroup label="Spayed / Neutered">
          <SegmentedControl
            ariaLabel="Spayed or neutered"
            options={YES_NO}
            value={p.spayedNeutered === null ? null : p.spayedNeutered ? "yes" : "no"}
            onChange={(v) => update({ spayedNeutered: v === "yes" })}
          />
        </FieldGroup>
        <Field label="Vaccination Status">
          <select value={p.vaccination} onChange={(e) => update({ vaccination: e.target.value as ProfileDetails["vaccination"] })} className={inputClass}>
            {Object.entries(VACCINATION_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      </div>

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

      {!locked && (
        <button
          type="button"
          onClick={handleContinue}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
        >
          <Check className="size-4" /> Continue
        </button>
      )}
    </fieldset>
  );
}
