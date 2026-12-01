// src/components/intake/PhotoCard.tsx
// One photo: thumbnail + Pawpularity score; the cover has a teal border; delete button on hover.
// The score's source badge is shown once, next to the "Upload Photos" step title (IntakeEditor).
// No issue tags (decision D1): the model only gives a score, it does not say what is wrong with a photo

import { X } from "lucide-react";
import type { IntakePhoto } from "@/types/intake";
import { formatPhotoScore, statusDisplay } from "@/lib/predictionDisplay";

interface PhotoCardProps {
  photo: IntakePhoto;
  isCover: boolean;
  isSuggested: boolean; // highest Pawpularity among this upload
  disabled?: boolean;
  onSelect: () => void;
  onRemove?: () => void; // omitted when photos cannot be deleted (editing an existing animal)
}

export default function PhotoCard({ photo, isCover, isSuggested, disabled, onSelect, onRemove }: PhotoCardProps) {
  const { rating } = photo;
  const ok = rating?.status === "ok" && rating.displayScore !== null;

  return (
    // h-full: every tile in the photo grid row (photos and "Add photo") has the same height
    <div className="group relative h-full">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={isCover}
        className={"flex h-full w-full flex-col rounded-xl border-2 bg-white p-1.5 text-left transition " + (isCover ? "border-teal-500 shadow-sm" : "border-slate-200 hover:border-slate-300")}
      >
        <div className="relative">
          <img src={photo.previewUrl} alt={photo.fileName} className="aspect-[4/3] w-full rounded-lg object-cover" />
        </div>
        <div className="mt-1.5 flex items-center gap-2 px-0.5 text-xs">
          {ok ? (
            <span className="whitespace-nowrap font-semibold text-slate-800">{formatPhotoScore(rating.displayScore!)}</span>
          ) : rating ? (
            <span className="text-red-600">{statusDisplay(rating.status, rating.reason).text}</span>
          ) : (
            <span className="text-slate-400">Not rated</span>
          )}
        </div>
        {/* Highest score in this upload: label on its own line under the score */}
        {isSuggested && <div className="px-0.5 text-xs font-medium text-green-600">Suggested cover</div>}
      </button>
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
