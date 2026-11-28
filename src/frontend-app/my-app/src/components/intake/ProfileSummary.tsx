// src/components/intake/ProfileSummary.tsx
// 右侧摘要卡片：封面、名字、属性、5 步进度
// 所有内容都从 draft 现算，左边任何修改都会实时反映在这里

import { Check, PawPrint } from "lucide-react";
import type { IntakeDraft } from "@/types/intake";
import { AGE_HINTS, INTAKE_STEPS, formatBreedLabel, getStepStatus } from "@/lib/intake";

export default function ProfileSummary({ draft }: { draft: IntakeDraft }) {
  const cover = draft.photos.find((p) => p.id === draft.coverPhotoId);
  const attrs = draft.attributes;
  const name = draft.profile.name.trim();

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="font-semibold text-slate-900">Profile Summary</h2>

      {/* 封面：没有照片时显示爪印占位 */}
      {cover ? (
        <img
          src={cover.previewUrl}
          alt="Cover"
          className="mt-4 aspect-[4/3] w-full rounded-lg object-cover"
        />
      ) : (
        <div className="mt-4 flex aspect-[4/3] w-full items-center justify-center rounded-lg bg-slate-100 text-slate-300">
          <PawPrint className="size-10" />
        </div>
      )}

      <div className="mt-4 text-lg font-bold text-slate-900">
        {name || <span className="text-slate-400">Unnamed friend</span>}
      </div>

      {attrs ? (
        <div className="mt-1 space-y-0.5 text-sm text-slate-500">
          <div>
            {attrs.species} • {formatBreedLabel(attrs)} • {attrs.ageGroup} ({AGE_HINTS[attrs.ageGroup]})
          </div>
          <div>{attrs.coatColor}</div>
        </div>
      ) : (
        <div className="mt-1 text-sm text-slate-400">Attributes appear after AI rating.</div>
      )}

      {/* 进度清单：和左边卡片用的是同一个 getStepStatus */}
      <ul className="mt-5 space-y-2.5">
        {INTAKE_STEPS.map(({ step, summaryLabel }) => {
          const status = getStepStatus(step, draft.completedStep);
          return (
            <li key={step} className="flex items-center gap-2 text-sm">
              {status === "completed" ? (
                <Check className="size-4 text-teal-600" />
              ) : (
                <span className="flex size-4 items-center justify-center">
                  <span
                    className={
                      "size-2.5 rounded-full " +
                      (status === "active" ? "bg-teal-600 ring-4 ring-teal-100" : "bg-slate-300")
                    }
                  />
                </span>
              )}
              <span
                className={
                  status === "active"
                    ? "font-semibold text-teal-800"
                    : status === "completed"
                      ? "text-slate-600"
                      : "text-slate-400"
                }
              >
                {summaryLabel}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
