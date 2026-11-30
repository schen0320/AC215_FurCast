// src/components/intake/PhotoCard.tsx
// One photo: thumbnail + Pawpularity score (PetFinder.my population, with source badge); the cover has a teal border; delete button on hover
// No issue tags (decision D1): the model only gives a score, it does not say what is wrong with a photo

import { X } from "lucide-react";
import type { IntakePhoto } from "@/types/intake";
import SourceBadge from "@/components/common/SourceBadge";
import { formatPhotoScore, statusDisplay } from "@/lib/predictionDisplay";

interface PhotoCardProps {
  photo: IntakePhoto;
  isCover: boolean;
  isSuggested: boolean; // highest Pawpularity among this upload
  disabled?: boolean;
  onSelect: () => void;
  onRemove?: () => void; // omitted when photos cannot be deleted (editing an existing animal)
  showBadge?: boolean; // false on the Edit profile page: one badge sits next to the step title instead
}

export default function PhotoCard({ photo, isCover, isSuggested, disabled, onSelect, onRemove, showBadge = true }: PhotoCardProps) {
  const { rating } = photo;
  const ok = rating?.status === "ok" && rating.displayScore !== null;

  return (
    <div className="group relative">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={isCover}
        className={"w-full rounded-xl border-2 bg-white p-1.5 text-left transition " + (isCover ? "border-teal-500 shadow-sm" : "border-slate-200 hover:border-slate-300")}
      >
        <img src={photo.previewUrl} alt={photo.fileName} className="aspect-[4/3] w-full rounded-lg object-cover" />
        <div className="mt-1.5 flex items-center justify-between gap-2 px-0.5 text-xs">
          {ok ? (
            <span className="font-semibold text-slate-800">{formatPhotoScore(rating.displayScore!)}</span>
          ) : rating ? (
            <span className="text-red-600">{statusDisplay(rating.status, rating.reason).text}</span>
          ) : (
            <span className="text-slate-400">Not rated</span>
          )}
          {isCover ? (
            <span className="font-medium text-teal-700">{isSuggested ? "Suggested cover" : "Cover photo"}</span>
          ) : isSuggested ? (
            <span className="text-slate-500">Highest score</span>
          ) : null}
        </div>
      </button>
      {rating && showBadge && (
        <span className="absolute bottom-2 right-2">
          <SourceBadge info={rating.sourceInfo} label="photo score" note={rating.meaning ?? undefined} align="right" />
        </span>
      )}
      {onRemove && (
      <button
        type="button"
        onClick={onRemove}
        disabled={disabled}
        aria-label={`Remove ${photo.fileName}`}
        className="absolute right-3 top-3 rounded-full bg-white/90 p-1 text-slate-600 opacity-0 shadow transition hover:text-red-600 focus:opacity-100 group-hover:opacity-100"
      >
        <X className="size-3.5" />
      </button>
      )}
    </div>
  );
}
