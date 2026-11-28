// src/components/intake/steps/ReviewPublishStep.tsx
// 步骤 5：只读汇总所有信息，每一块都能点 Edit 跳回对应步骤修改
// 这里不存任何数据，全部从 draft 读取，所以前面改了什么，这里立刻同步

import { useState, type ReactNode } from "react";
import { CircleCheck, LoaderCircle, Pencil, Send } from "lucide-react";
import type { IntakeDraft, YesNoUnknown } from "@/types/intake";
import {
  AGE_HINTS,
  PHOTO_ISSUE_LABELS,
  SEX_LABELS,
  VACCINATION_LABELS,
  formatBreedLabel,
  getEditedAttributeFields,
} from "@/lib/intake";
import { formatShortDate } from "@/lib/format";
import { getPublishBlockers } from "@/lib/publishAnimal";

interface ReviewPublishStepProps {
  draft: IntakeDraft;
  onEditStep: (step: number) => void;
  onPublish: () => Promise<string | null>; // 返回错误信息，成功返回 null
  onViewDashboard: () => void;
  onStartNew: () => void;
}

const YES_NO_UNKNOWN_LABELS: Record<YesNoUnknown, string> = {
  yes: "Yes",
  no: "No",
  unknown: "Unknown",
};

export default function ReviewPublishStep({
  draft,
  onEditStep,
  onPublish,
  onViewDashboard,
  onStartNew,
}: ReviewPublishStepProps) {
  const [publishing, setPublishing] = useState(false);
  const [publishError, setPublishError] = useState<string | null>(null);

  // 已发布：只显示成功提示
  if (draft.completedStep === 5) {
    return (
      <div className="flex flex-col items-center rounded-xl bg-teal-50 px-6 py-10 text-center">
        <CircleCheck className="size-10 text-teal-600" />
        <h3 className="mt-3 text-lg font-semibold text-slate-900">
          {draft.profile.name} has been published
        </h3>
        <p className="mt-1 text-sm text-slate-600">
          The profile is now on the dashboard.
        </p>
        <div className="mt-5 flex gap-3">
          <button
            type="button"
            onClick={onViewDashboard}
            className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
          >
            View on Dashboard
          </button>
          <button
            type="button"
            onClick={onStartNew}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Start new intake
          </button>
        </div>
      </div>
    );
  }

  const blockers = getPublishBlockers(draft);

  async function handlePublish() {
    setPublishing(true);
    setPublishError(null);
    const error = await onPublish();
    setPublishError(error);
    setPublishing(false);
  }

  const { profile: p, attributes: attrs } = draft;
  const cover = draft.photos.find((ph) => ph.id === draft.coverPhotoId);
  const others = draft.photos.filter((ph) => ph.id !== draft.coverPhotoId);
  const edited = getEditedAttributeFields(draft.aiEstimates, attrs);
  const descriptionEdited =
    draft.aiDescription !== null && draft.description.trim() !== draft.aiDescription.trim();

  return (
    <div className="space-y-4">
      {/* ---------- 照片 ---------- */}
      <ReviewBlock title="Photos" onEdit={() => onEditStep(1)}>
        <div className="flex items-start gap-4">
          {cover && (
            <img src={cover.previewUrl} alt="Cover" className="h-24 w-32 shrink-0 rounded-lg object-cover" />
          )}
          <div className="text-sm text-slate-600">
            <div>
              {draft.photos.length} photo{draft.photos.length === 1 ? "" : "s"}
              {cover?.rating && <> • cover score {cover.rating.score}/100</>}
            </div>
            {/* 其他照片的小缩略图 */}
            {others.length > 0 && (
              <div className="mt-2 flex gap-1.5">
                {others.map((ph) => (
                  <img
                    key={ph.id}
                    src={ph.previewUrl}
                    alt={ph.fileName}
                    title={ph.rating?.issue ? PHOTO_ISSUE_LABELS[ph.rating.issue] : ph.fileName}
                    className="size-10 rounded object-cover opacity-80"
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      </ReviewBlock>

      {/* ---------- AI 属性 ---------- */}
      <ReviewBlock title="Attributes" onEdit={() => onEditStep(2)}>
        {attrs ? (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
            <Item label="Species" edited={edited.has("species")}>{attrs.species}</Item>
            <Item label="Breed" edited={edited.has("breed")}>{formatBreedLabel(attrs)}</Item>
            <Item label="Age" edited={edited.has("ageGroup")}>
              {attrs.ageGroup} ({AGE_HINTS[attrs.ageGroup]})
            </Item>
            <Item label="Coat color" edited={edited.has("coatColor")}>{attrs.coatColor}</Item>
          </dl>
        ) : (
          <Missing />
        )}
      </ReviewBlock>

      {/* ---------- 档案 ---------- */}
      <ReviewBlock title="Profile details" onEdit={() => onEditStep(3)}>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
          <Item label="Name">{p.name || <Missing />}</Item>
          <Item label="Sex">{SEX_LABELS[p.sex]}</Item>
          <Item label="Intake date">{p.intakeDate ? formatShortDate(p.intakeDate) : <Missing />}</Item>
          <Item label="Spayed / Neutered">
            {p.spayedNeutered === null ? <Missing /> : p.spayedNeutered ? "Yes" : "No"}
          </Item>
          <Item label="Vaccination">{VACCINATION_LABELS[p.vaccination]}</Item>
          <Item label="Good with kids">{YES_NO_UNKNOWN_LABELS[p.goodWithKids]}</Item>
          <Item label="Good with dogs">{YES_NO_UNKNOWN_LABELS[p.goodWithDogs]}</Item>
          <Item label="Good with cats">{YES_NO_UNKNOWN_LABELS[p.goodWithCats]}</Item>
          <Item label="Special needs" wide>{p.specialNeeds || "None observed"}</Item>
          <Item label="Behavior notes" wide>{p.behaviorNotes || <Missing />}</Item>
        </dl>
      </ReviewBlock>

      {/* ---------- 描述 ---------- */}
      <ReviewBlock title="Description" onEdit={() => onEditStep(4)} edited={descriptionEdited}>
        {draft.description ? (
          <p className="text-sm leading-relaxed text-slate-700">{draft.description}</p>
        ) : (
          <Missing />
        )}
      </ReviewBlock>

      {/* ---------- 发布 ---------- */}
      <div className="flex items-center gap-4 border-t border-slate-200 pt-4">
        <button
          type="button"
          onClick={handlePublish}
          disabled={publishing || blockers.length > 0}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-5 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {publishing ? <LoaderCircle className="size-4 animate-spin" /> : <Send className="size-4" />}
          {publishing ? "Publishing..." : "Publish"}
        </button>
        {blockers.length > 0 && (
          <span className="text-sm text-slate-500">Add {blockers.join(", ")} before publishing.</span>
        )}
      </div>
      {publishError && <p className="text-sm text-red-600">{publishError}</p>}
    </div>
  );
}

// ---------- 子组件 ----------

function ReviewBlock({
  title,
  onEdit,
  edited = false,
  children,
}: {
  title: string;
  onEdit: () => void;
  edited?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-700">{title}</h3>
          {edited && <EditedTag />}
        </div>
        <button
          type="button"
          onClick={onEdit}
          className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:text-teal-900"
        >
          <Pencil className="size-3" />
          Edit
        </button>
      </div>
      {children}
    </div>
  );
}

// 一个字段：标签 + 值；wide = 占满两列；edited = 员工改过 AI 的结果
function Item({
  label,
  edited = false,
  wide = false,
  children,
}: {
  label: string;
  edited?: boolean;
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={wide ? "col-span-2" : ""}>
      <dt className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-slate-400">
        {label}
        {edited && <EditedTag />}
      </dt>
      <dd className="mt-0.5 text-sm text-slate-900">{children}</dd>
    </div>
  );
}

function EditedTag() {
  return (
    <span
      title="Changed from the AI suggestion"
      className="rounded bg-amber-100 px-1 py-px text-[10px] font-semibold uppercase tracking-normal text-amber-800"
    >
      Edited
    </span>
  );
}

function Missing() {
  return <span className="text-slate-400">Not provided</span>;
}
