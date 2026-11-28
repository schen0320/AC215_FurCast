// src/components/intake/steps/ProfileDetailsStep.tsx
// 步骤 3：员工填写档案；点按钮后生成描述并进入步骤 4

import { useState, type Dispatch } from "react";
import { Check, LoaderCircle } from "lucide-react";
import type {
  IntakeDraft,
  ProfileDetails,
  Sex,
  VaccinationStatus,
  YesNoUnknown,
} from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { SEX_LABELS, VACCINATION_LABELS, todayIso } from "@/lib/intake";
import { generateDescription } from "@/services/intakeAi";
import { Field, FieldGroup, inputClass } from "@/components/intake/formFields";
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
  // 点过一次提交后才显示“必填”错误，避免一打开页面就满屏红字
  const [submitted, setSubmitted] = useState(false);

  // 所有字段共用一个更新函数
  const update = (patch: Partial<ProfileDetails>) => dispatch({ type: "profile/update", patch });

  // ---------- 校验 ----------
  // 校验规则写成普通的计算：每次渲染根据当前字段现算，不需要额外的 state
  // "2026-10-15" 这种格式的日期字符串可以直接按字符串比较大小
  const errors = {
    name: !p.name.trim() ? "Name is required." : undefined,
    intakeDate: !p.intakeDate
      ? "Intake date is required."
      : p.intakeDate > todayIso()
        ? "Intake date can't be in the future."
        : undefined,
  };
  const isValid = !errors.name && !errors.intakeDate;

  // 点过一次提交后才把错误显示出来
  const nameError = submitted ? errors.name : undefined;
  const dateError = submitted ? errors.intakeDate : undefined;

  async function handleSaveAndGenerate() {
    setSubmitted(true);
    if (!isValid || !draft.attributes) return;

    setLoading(true);
    setError(null);
    try {
      const result = await generateDescription({ profile: p, attributes: draft.attributes });
      dispatch({ type: "description/set", text: result.description, fromAi: true });
      dispatch({ type: "step/complete", step: 3 });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate a description.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <Field label="Name" error={nameError}>
        <input
          value={p.name}
          onChange={(e) => update({ name: e.target.value })}
          placeholder="e.g. Luna"
          className={inputClass + (nameError ? " border-red-400" : "")}
        />
      </Field>

      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Sex">
          <select
            value={p.sex}
            onChange={(e) => update({ sex: e.target.value as Sex })}
            className={inputClass}
          >
            {/* Object.entries 把 { female: "Female", ... } 变成 [["female","Female"], ...] */}
            {Object.entries(SEX_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Intake Date" error={dateError}>
          <input
            type="date"
            value={p.intakeDate}
            max={todayIso()} // 日期选择器里未来的日期直接不可选
            onChange={(e) => update({ intakeDate: e.target.value })}
            className={inputClass + (dateError ? " border-red-400" : "")}
          />
        </Field>

        <FieldGroup label="Spayed / Neutered">
          {/* 数据里是 true/false/null，控件用 "yes"/"no"，在这里来回转换 */}
          <SegmentedControl
            ariaLabel="Spayed or neutered"
            options={YES_NO}
            value={p.spayedNeutered === null ? null : p.spayedNeutered ? "yes" : "no"}
            onChange={(v) => update({ spayedNeutered: v === "yes" })}
          />
        </FieldGroup>
        <Field label="Vaccination Status">
          <select
            value={p.vaccination}
            onChange={(e) => update({ vaccination: e.target.value as VaccinationStatus })}
            className={inputClass}
          >
            {Object.entries(VACCINATION_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      </div>

      {/* 同一个 SegmentedControl 用 3 次，只是绑定的字段不同 */}
      <FieldGroup label="Good with Kids">
        <SegmentedControl
          ariaLabel="Good with kids"
          options={YES_NO_UNKNOWN}
          value={p.goodWithKids}
          onChange={(v) => update({ goodWithKids: v })}
        />
      </FieldGroup>
      <FieldGroup label="Good with Dogs">
        <SegmentedControl
          ariaLabel="Good with dogs"
          options={YES_NO_UNKNOWN}
          value={p.goodWithDogs}
          onChange={(v) => update({ goodWithDogs: v })}
        />
      </FieldGroup>
      <FieldGroup label="Good with Cats">
        <SegmentedControl
          ariaLabel="Good with cats"
          options={YES_NO_UNKNOWN}
          value={p.goodWithCats}
          onChange={(v) => update({ goodWithCats: v })}
        />
      </FieldGroup>

      <Field label="Special Needs">
        <input
          value={p.specialNeeds}
          onChange={(e) => update({ specialNeeds: e.target.value })}
          placeholder="None observed"
          className={inputClass}
        />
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

      <div>
        <button
          type="button"
          onClick={handleSaveAndGenerate}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {loading ? <LoaderCircle className="size-4 animate-spin" /> : <Check className="size-4" />}
          {loading ? "Generating description..." : "Save & generate description"}
        </button>
        {/* 提交过但还有错误时，在按钮旁边再提示一次（表单很长，错误可能在屏幕外） */}
        {submitted && !isValid && (
          <p className="mt-3 text-sm text-red-600">Please fix the highlighted fields above.</p>
        )}
        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      </div>
    </div>
  );
}
