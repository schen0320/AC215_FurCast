// src/components/intake/steps/AttributeEstimatesStep.tsx
// 步骤 2：展示 AI 估计的物种、品种、年龄、毛色；可以编辑后确认

import { useState, type Dispatch, type ReactNode } from "react";
import { Check, Pencil, Plus, X } from "lucide-react";
import type { AgeGroup, Species } from "@/types/animal";
import type { BreedPrediction, IntakeDraft } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { AGE_HINTS } from "@/lib/intake";
import { Field, FieldGroup, inputClass } from "@/components/intake/formFields";

const SPECIES_OPTIONS: Species[] = ["Dog", "Cat"];
const AGE_OPTIONS: AgeGroup[] = ["Puppy", "Kitten", "Young", "Adult", "Senior"];

interface AttributeEstimatesStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function AttributeEstimatesStep({ draft, dispatch }: AttributeEstimatesStepProps) {
  // 只读 / 编辑 两种模式，只影响这个步骤的显示，放在组件内部
  const [editing, setEditing] = useState(false);

  const attrs = draft.attributes;
  if (!attrs) {
    return <p className="text-sm text-slate-500">Run AI rating in step 1 to see estimates.</p>;
  }

  // ---------- 品种列表的增 / 改 / 删 ----------
  // 每次都生成一个新数组交给 reducer，不直接改原数组
  const setBreeds = (breeds: BreedPrediction[]) =>
    dispatch({ type: "attributes/update", patch: { breeds } });

  const renameBreed = (index: number, name: string) =>
    setBreeds(attrs.breeds.map((b, i) => (i === index ? { ...b, breed: name } : b)));

  const removeBreed = (index: number) => setBreeds(attrs.breeds.filter((_, i) => i !== index));

  // 员工手动加的品种没有模型概率，记为 0
  const addBreed = () => setBreeds([...attrs.breeds, { breed: "", probability: 0 }]);

  // 退出编辑时，把留空的品种行清理掉
  function finishEditing() {
    const cleaned = attrs!.breeds.filter((b) => b.breed.trim() !== "");
    if (cleaned.length !== attrs!.breeds.length) setBreeds(cleaned);
    setEditing(false);
  }

  return (
    <div>
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-5">
        <h3 className="font-semibold text-slate-900">Estimated Attributes</h3>

        {editing ? (
          // ---------- 编辑模式 ----------
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <Field label="Species">
              <select
                value={attrs.species}
                onChange={(e) =>
                  dispatch({ type: "attributes/update", patch: { species: e.target.value as Species } })
                }
                className={inputClass}
              >
                {SPECIES_OPTIONS.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </Field>
            <Field label="Age group">
              <select
                value={attrs.ageGroup}
                onChange={(e) =>
                  dispatch({ type: "attributes/update", patch: { ageGroup: e.target.value as AgeGroup } })
                }
                className={inputClass}
              >
                {AGE_OPTIONS.map((a) => (
                  <option key={a} value={a}>
                    {a} ({AGE_HINTS[a]})
                  </option>
                ))}
              </select>
            </Field>

            {/* 品种：每一行一个输入框，可以改、删、加 */}
            <div className="sm:col-span-2">
              <FieldGroup label="Breeds (most likely first)">
                <div className="space-y-2">
                  {attrs.breeds.map((b, i) => (
                    // 用位置当 key：品种名正在被编辑，可能为空或重复
                    <div key={i} className="flex items-center gap-2">
                      <input
                        value={b.breed}
                        onChange={(e) => renameBreed(i, e.target.value)}
                        placeholder="Breed name"
                        aria-label={`Breed ${i + 1}`}
                        className={inputClass}
                      />
                      <button
                        type="button"
                        onClick={() => removeBreed(i)}
                        aria-label={`Remove breed ${i + 1}`}
                        className="rounded-md p-2 text-slate-400 hover:bg-slate-200 hover:text-red-600"
                      >
                        <X className="size-4" />
                      </button>
                    </div>
                  ))}
                  <button
                    type="button"
                    onClick={addBreed}
                    className="inline-flex items-center gap-1 text-sm font-medium text-teal-700 hover:text-teal-900"
                  >
                    <Plus className="size-4" />
                    Add breed
                  </button>
                </div>
              </FieldGroup>
            </div>

            <Field label="Coat color">
              <input
                value={attrs.coatColor}
                onChange={(e) => dispatch({ type: "attributes/update", patch: { coatColor: e.target.value } })}
                className={inputClass}
              />
            </Field>
          </div>
        ) : (
          // ---------- 只读模式 ----------
          <div className="mt-2 divide-y divide-slate-200">
            <AttrRow label="Species">{attrs.species}</AttrRow>
            <AttrRow label="Breed predictions">
              {attrs.breeds.length > 0 ? (
                <ul className="space-y-1">
                  {attrs.breeds.map((b, i) => (
                    <li key={i}>{b.breed}</li>
                  ))}
                </ul>
              ) : (
                <span className="text-slate-400">No breed specified</span>
              )}
            </AttrRow>
            <AttrRow label="Age">
              {attrs.ageGroup} <span className="text-slate-400">({AGE_HINTS[attrs.ageGroup]})</span>
            </AttrRow>
            <AttrRow label="Coat color">{attrs.coatColor}</AttrRow>
          </div>
        )}

        {/* 混种勾选：两种模式下都能直接改 */}
        <label className="mt-4 flex w-fit cursor-pointer items-center gap-2 text-sm font-medium text-slate-800">
          <input
            type="checkbox"
            checked={attrs.isMixed}
            onChange={(e) => dispatch({ type: "attributes/update", patch: { isMixed: e.target.checked } })}
            className="size-4 accent-teal-600"
          />
          Mark as Mixed breed
        </label>
      </div>

      <div className="mt-4 flex gap-3">
        <button
          type="button"
          onClick={() => (editing ? finishEditing() : setEditing(true))}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <Pencil className="size-3.5" />
            Edit
        </button>
        <button
          type="button"
          onClick={() => {
            if (editing) finishEditing();
            dispatch({ type: "step/complete", step: 2 });
          }}
          className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-teal-700"
        >
          <Check className="size-4" />
          Looks good
        </button>
      </div>
    </div>
  );
}

function AttrRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="py-3">
      <div className="text-[11px] font-medium uppercase tracking-wide text-slate-400">{label}</div>
      <div className="mt-1 text-sm text-slate-900">{children}</div>
    </div>
  );
}
