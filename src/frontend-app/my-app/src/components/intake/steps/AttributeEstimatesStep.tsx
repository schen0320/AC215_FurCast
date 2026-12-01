// src/components/intake/steps/AttributeEstimatesStep.tsx
// Step 2: breed model result (reference) + attributes prefilled by rules and confirmed by staff.
// The attributes are editable right away; "Looks good" finishes the step.
//   Species: rule (from the breed model's top-1 Oxford class), editable
//   Austin breed: prefilled from the D2 map only when the model is confident ("candidate")
//   Mixed / age group / age / coat color: staff

import { useState, type Dispatch } from "react";
import { Check } from "lucide-react";
import type { IntakeAttributes, IntakeDraft } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import type { AgeGroup, SourceInfo, Species } from "@/types/api";
import { draftAgeDays, draftAgeGroup } from "@/lib/intake";
import { formatOxfordBreed, formatPercent, statusDisplay } from "@/lib/predictionDisplay";
import {
  AGE_DAYS_RULE_ID,
  AGE_GROUP_HINTS,
  AGE_GROUP_NOTE,
  AGE_GROUP_RULE_ID,
  AUSTIN_BREED_RULE_ID,
  COMMON_COAT_COLORS,
  OXFORD_CAT_CLASSES,
  OXFORD_DOG_CLASSES,
  type AgeUnit,
} from "@/config/rules";
import { BREEDS_AT_INTAKE } from "@/config/austinVocabulary";
import { Field, Select, inputClass } from "@/components/intake/formFields";
import SourceBadge from "@/components/common/SourceBadge";

const SPECIES_OPTIONS: Species[] = ["Dog", "Cat"];
const AGE_GROUPS: AgeGroup[] = ["Puppy", "Kitten", "Young", "Adult", "Senior"];
const AGE_UNITS: AgeUnit[] = ["years", "months", "days"];
const STAFF: SourceInfo = { source: "staff" };
const OTHER = "__other__";

// Breed choices = Austin model categories + breed-model (Oxford-IIIT) classes, without duplicates,
// filtered by species. Breeds outside the Austin list (e.g. Ragdoll) are still sent as typed; the
// Austin model treats them as an uncommon breed. Staff can also type any other breed.
const austinBreeds = new Set<string>(BREEDS_AT_INTAKE);
const AUSTIN_CAT_BREEDS = new Set(["Domestic Long Hair", "Domestic Medium Hair", "Domestic Shorthair", "Siamese"]);
const breedList = (austin: readonly string[], oxford: readonly string[]) =>
  [...new Set([...austin, ...oxford.map(formatOxfordBreed)])].sort((a, b) => a.localeCompare(b));
const BREED_OPTIONS: Record<Species, string[]> = {
  Cat: breedList(BREEDS_AT_INTAKE.filter((b) => AUSTIN_CAT_BREEDS.has(b)), OXFORD_CAT_CLASSES),
  Dog: breedList(BREEDS_AT_INTAKE.filter((b) => !AUSTIN_CAT_BREEDS.has(b)), OXFORD_DOG_CLASSES),
};
const ALL_BREEDS = breedList(BREEDS_AT_INTAKE, [...OXFORD_CAT_CLASSES, ...OXFORD_DOG_CLASSES]);

interface AttributeEstimatesStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function AttributeEstimatesStep({ draft, dispatch }: AttributeEstimatesStepProps) {
  const e = draft.estimate;
  const attrs = draft.attributes;
  // Coat color "Other…" selected (value may still be empty while staff type it)
  const [otherColor, setOtherColor] = useState(
    () => !!attrs?.colorAtIntake && !(COMMON_COAT_COLORS as readonly string[]).includes(attrs.colorAtIntake)
  );

  // New intake: needs the step-1 estimate. Editing an existing animal: attributes exist even without a breed result.
  if (!attrs || (!e && !draft.editingAnimalId)) {
    return <p className="text-sm text-slate-500">Add photos in step 1: they are rated and the breed is estimated automatically.</p>;
  }

  const update = (patch: Partial<IntakeAttributes>) => dispatch({ type: "attributes/update", patch });

  const bm = e?.breedModel ?? null;
  const top = bm?.predictions?.[0];
  const suggestion = e?.austinBreedSuggestion ?? null;
  const ageDays = draftAgeDays(draft);
  const ageInvalid = ageDays !== null && Number.isNaN(ageDays);
  const ageGroup = draftAgeGroup(draft);
  const speciesSource: SourceInfo = attrs.speciesSource === "rule" && e ? e.speciesFromBreed.sourceInfo : STAFF;
  const breedSource: SourceInfo | null =
    attrs.breedSource === "rule" && suggestion ? suggestion.sourceInfo : attrs.breedSource === "staff" ? STAFF : null;
  const ageGroupSource: SourceInfo | null =
    attrs.ageGroupSource === "staff" ? STAFF : ageGroup ? { source: "rule", ruleId: AGE_GROUP_RULE_ID, basedOn: "approximate age" } : null;
  const colorSelect = otherColor ? OTHER : attrs.colorAtIntake;
  const breedOptions = attrs.species ? BREED_OPTIONS[attrs.species] : ALL_BREEDS;
  const breedOutsideAustin = !!attrs.breedAtIntake.trim() && !austinBreeds.has(attrs.breedAtIntake.trim());

  return (
    <div className="space-y-4">
      {/* ---------- Breed model (reference) ---------- */}
      {bm ? (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-5">
          {/* Plain "Breed" heading; the predicted breeds follow */}
          <h3 className="font-semibold text-slate-900">Breed</h3>
          {bm.predictions ? (
            <>
              {bm.assessment?.isUncertain && (
                <p className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-sm font-medium text-amber-800">
                  {bm.assessment.displayLabel}
                  {bm.assessment.requiresHumanReview && " — staff review recommended"}
                </p>
              )}
              <ol className="mt-3 space-y-1">
                {bm.predictions.map((c, i) => (
                  <li key={c.breed} className="flex justify-between text-sm">
                    <span className={i === 0 ? "font-medium text-slate-900" : "text-slate-700"}>
                      {i + 1}. {formatOxfordBreed(c.breed)}
                    </span>
                    <span className="tabular-nums text-slate-500">{formatPercent(c.probability)}</span>
                  </li>
                ))}
              </ol>
            </>
          ) : (
            <p className="mt-3 text-sm text-red-600">
              {statusDisplay(bm.status, bm.reason).text}: {statusDisplay(bm.status, bm.reason).sub}
            </p>
          )}
        </div>
      ) : (
        <p className="text-sm text-slate-500">No breed model result for this animal (no photo was scored at intake).</p>
      )}

      {/* ---------- Attributes confirmed by staff ---------- */}
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-5">
        <h3 className="font-semibold text-slate-900">Profile attributes</h3>

        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <Field label={<>Species<SourceBadge info={speciesSource} label="species" note={attrs.speciesSource === "rule" ? "Cat or dog, from the breed model's top class (Oxford-IIIT species list)." : undefined} /></>}>
            <Select value={attrs.species ?? ""} onChange={(ev) => update({ species: (ev.target.value || null) as Species | null })}>
              <option value="">Select…</option>
              {SPECIES_OPTIONS.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </Select>
          </Field>
          <Field
            label={<>Breed (Austin vocabulary){breedSource && <SourceBadge info={breedSource} label="breed" note={attrs.breedSource === "rule" ? "Exact name match from the breed model's top class; prefilled because the model was confident." : undefined} />}</>}
          >
            <input
              list="austin-breeds"
              value={attrs.breedAtIntake}
              onChange={(ev) => update({ breedAtIntake: ev.target.value })}
              placeholder="Search or type a breed"
              maxLength={100}
              className={inputClass}
            />
            <datalist id="austin-breeds">
              {breedOptions.map((b) => (
                <option key={b} value={b} />
              ))}
            </datalist>
            {breedOutsideAustin && (
              <span className="mt-1 block text-xs text-slate-500">Not an Austin model category; the Austin model treats it as an uncommon breed.</span>
            )}
          </Field>

          <Field label={<>Age group{ageGroupSource && <SourceBadge info={ageGroupSource} label="age group" note={AGE_GROUP_NOTE} />}</>}>
            <Select value={attrs.ageGroup} onChange={(ev) => update({ ageGroup: ev.target.value as AgeGroup | "" })}>
              <option value="">Not set</option>
              {AGE_GROUPS.map((g) => (
                <option key={g} value={g}>
                  {g} ({AGE_GROUP_HINTS[g]})
                </option>
              ))}
            </Select>
            <span className="mt-1 block text-xs text-slate-500">Filled in from the age until you choose one. Display only, not a model input.</span>
          </Field>
          <Field
            label={<>Approximate age{ageDays !== null && !ageInvalid && <SourceBadge info={{ source: "rule", ruleId: AGE_DAYS_RULE_ID }} label="age in days" note="Entered by staff; converted to days for the model." />}</>}
            error={ageInvalid ? "Use a number ≥ 0, or leave it blank if unknown." : undefined}>
            <div className="flex gap-2">
              <input
                inputMode="decimal"
                aria-label="Age"
                value={attrs.ageValue}
                onChange={(ev) => update({ ageValue: ev.target.value })}
                placeholder="Unknown"
                className={inputClass}
              />
              <Select aria-label="Age unit" value={attrs.ageUnit} onChange={(ev) => update({ ageUnit: ev.target.value as AgeUnit })} wrapperClassName="w-32 shrink-0">
                {AGE_UNITS.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </Select>
            </div>
            {ageDays !== null && !ageInvalid && <span className="mt-1 block text-xs text-slate-500">Sent to the model as {ageDays} days.</span>}
          </Field>

          <Field label="Coat color">
            <Select
              value={colorSelect}
              onChange={(ev) => {
                if (ev.target.value === OTHER) {
                  setOtherColor(true);
                  update({ colorAtIntake: "" });
                } else {
                  setOtherColor(false);
                  update({ colorAtIntake: ev.target.value });
                }
              }}
            >
              <option value="">Unknown</option>
              {COMMON_COAT_COLORS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
              <option value={OTHER}>Other…</option>
            </Select>
            {otherColor && (
              <input
                value={attrs.colorAtIntake}
                onChange={(ev) => update({ colorAtIntake: ev.target.value })}
                placeholder="Type the color"
                aria-label="Other coat color"
                maxLength={100}
                className={inputClass + " mt-2"}
              />
            )}
          </Field>
          <label className="flex cursor-pointer items-center gap-2 self-end pb-2 text-sm font-medium text-slate-800">
            <input type="checkbox" checked={attrs.isMixed} onChange={(ev) => update({ isMixed: ev.target.checked })} className="size-4 accent-teal-600" />
            Mixed breed
          </label>
        </div>

        {/* Mapping hint: when the model is uncertain, show the mapped breed but do not prefill */}
        {suggestion && !suggestion.prefill && attrs.breedAtIntake !== suggestion.value && (
          <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-slate-600">
            The model's top candidate maps to <strong>{suggestion.value}</strong> (uncertain, so not filled in).
            <SourceBadge info={{ source: "rule", ruleId: AUSTIN_BREED_RULE_ID }} label="breed hint" />
            <button type="button" onClick={() => update({ breedAtIntake: suggestion.value })} className="font-medium text-teal-700 underline underline-offset-2">
              Use this
            </button>
          </p>
        )}
        {!suggestion && top && (
          <p className="mt-3 text-sm text-slate-500">
            {formatOxfordBreed(top.breed)} is not an Austin model category, so it was not filled in. You can still choose it from the breed list.
          </p>
        )}
        {bm && (
          <p className="mt-2 text-xs text-slate-500">
            Mixed breed is a staff decision. {bm.assessment?.isUncertain ? "The model flagged this breed as uncertain, which" : "The model's uncertainty check"} does not prove mixed ancestry.
          </p>
        )}
      </div>

      <div className="flex gap-3">
        <button
          type="button"
          onClick={() => dispatch({ type: "step/complete", step: 2 })}
          disabled={!attrs.species || ageInvalid || (otherColor && !attrs.colorAtIntake.trim())}
          className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          <Check className="size-4" />
          Looks good
        </button>
      </div>
    </div>
  );
}
