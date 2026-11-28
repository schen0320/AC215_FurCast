// src/components/intake/PhotoCard.tsx
// 一张照片：缩略图 + 分数 + 问题标签，封面有绿框，悬停显示删除按钮

import { X } from "lucide-react";
import type { IntakePhoto } from "@/types/intake";
import { PHOTO_ISSUE_LABELS } from "@/lib/intake";

interface PhotoCardProps {
  photo: IntakePhoto;
  isCover: boolean;
  onSelect: () => void; // 点击 = 设为封面
  onRemove: () => void;
}

export default function PhotoCard({ photo, isCover, onSelect, onRemove }: PhotoCardProps) {
  const { rating } = photo;

  return (
    // group：让子元素能用 group-hover，鼠标悬停在卡片上时才显示删除按钮
    <div className="group relative">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={isCover}
        className={
          "w-full rounded-xl border-2 bg-white p-1.5 text-left transition " +
          (isCover ? "border-teal-500 shadow-sm" : "border-slate-200 hover:border-slate-300")
        }
      >
        <img
          src={photo.previewUrl}
          alt={photo.fileName}
          className="aspect-[4/3] w-full rounded-lg object-cover"
        />

        <div className="mt-1.5 flex items-center justify-between gap-2 px-0.5 text-xs">
          {rating ? (
            <span className={"rounded px-1.5 py-0.5 font-semibold text-white " + scoreColor(rating.score)}>
              {rating.score}
            </span>
          ) : (
            <span className="text-slate-400">Not rated</span>
          )}

          {/* 右侧文字：封面 > 问题标签 > 没问题 */}
          {isCover ? (
            <span className="font-medium text-teal-700">Cover photo</span>
          ) : rating?.issue ? (
            <span className="text-orange-600">{PHOTO_ISSUE_LABELS[rating.issue]}</span>
          ) : rating ? (
            <span className="text-slate-500">Looks good</span>
          ) : null}
        </div>
      </button>

      {/* 删除按钮：平时隐藏，悬停或键盘聚焦时显示 */}
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Remove ${photo.fileName}`}
        className="absolute right-3 top-3 rounded-full bg-white/90 p-1 text-slate-600 opacity-0 shadow transition hover:text-red-600 focus:opacity-100 group-hover:opacity-100"
      >
        <X className="size-3.5" />
      </button>
    </div>
  );
}

function scoreColor(score: number): string {
  if (score >= 70) return "bg-teal-600";
  if (score >= 50) return "bg-slate-600";
  return "bg-slate-400";
}
