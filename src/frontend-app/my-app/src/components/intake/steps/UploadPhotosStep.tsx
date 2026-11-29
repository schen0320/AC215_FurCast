// src/components/intake/steps/UploadPhotosStep.tsx
// Step 1: upload photos (BFF) + photo scores (Pawpularity) + breed model (cover photo)

import { useRef, useState, type ChangeEvent, type Dispatch } from "react";
import { ChevronDown, ChevronUp, LoaderCircle, Plus, Sparkles } from "lucide-react";
import type { IntakeDraft, IntakePhoto } from "@/types/intake";
import type { IntakeAction } from "@/lib/intakeReducer";
import { estimateAttributes, ratePhotos, uploadPhotos } from "@/services/intakeAi";
import { ApiError, deleteIntakePhoto, uploadAnimalPhoto } from "@/services/api";
import { PHOTO_TIPS, PHOTO_TIPS_RULE_ID } from "@/config/rules";
import PhotoCard from "@/components/intake/PhotoCard";
import SourceBadge from "@/components/common/SourceBadge";

const MAX_BYTES = 8 * 1024 * 1024;

interface UploadPhotosStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
}

export default function UploadPhotosStep({ draft, dispatch }: UploadPhotosStepProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [phase, setPhase] = useState<null | "uploading" | "rating" | "estimating">(null);
  const [error, setError] = useState<string | null>(null);
  const [tipsOpen, setTipsOpen] = useState(false);
  const busy = phase !== null;

  // The server no longer knows this draft (e.g. mock data reset on reload): start over with photos
  function handleLostIntake(e: unknown): boolean {
    if (e instanceof ApiError && e.code === "INTAKE_NOT_FOUND") {
      dispatch({ type: "photos/clear" });
      setError("The server no longer has this draft's photos (mock data resets on page reload). Please add the photos again.");
      return true;
    }
    return false;
  }

  // ---------- Pick and upload files ----------
  async function handleFilesSelected(e: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    e.target.value = "";
    if (files.length === 0) return;
    const bad = files.find((f) => !["image/jpeg", "image/png"].includes(f.type) || f.size > MAX_BYTES);
    if (bad) {
      setError(`${bad.name}: use a JPEG or PNG up to 8 MB.`);
      return;
    }
    setPhase("uploading");
    setError(null);
    // Editing an existing animal: each photo is added to the animal and scored right away
    if (draft.editingAnimalId) {
      try {
        for (const f of files) {
          const r = await uploadAnimalPhoto(draft.editingAnimalId, f);
          dispatch({ type: "photos/add", photos: [{ id: r.photoId, fileName: f.name, previewUrl: r.photoUrl, rating: r.photoScore }] });
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Upload failed.");
      } finally {
        setPhase(null);
      }
      return;
    }
    try {
      const { intakeId, photos } = await uploadPhotos(draft.intakeId, files);
      if (intakeId !== draft.intakeId) dispatch({ type: "intake/set", intakeId });
      const added: IntakePhoto[] = photos.map((p) => ({ id: p.photoId, fileName: p.fileName, previewUrl: p.url, rating: null }));
      dispatch({ type: "photos/add", photos: added });
    } catch (err) {
      if (!handleLostIntake(err)) setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setPhase(null);
    }
  }

  async function handleRemove(photo: IntakePhoto) {
    setError(null);
    try {
      if (draft.intakeId) await deleteIntakePhoto(draft.intakeId, photo.id);
      dispatch({ type: "photos/remove", id: photo.id });
    } catch (err) {
      if (!handleLostIntake(err)) setError(err instanceof Error ? err.message : "Could not remove the photo.");
    }
  }

  // ---------- Rating + breed model (two slow requests, run one after the other) ----------
  async function handleRunModels() {
    if (!draft.intakeId) return;
    setError(null);
    try {
      setPhase("rating");
      const rating = await ratePhotos({ intakeId: draft.intakeId, photos: draft.photos.map((p) => ({ id: p.id, fileName: p.fileName })) });
      dispatch({ type: "photos/applyRatings", ratings: rating.ratings, suggestedCoverId: rating.suggestedCoverId });

      const cover = rating.suggestedCoverId ?? draft.coverPhotoId ?? draft.photos[0].id;
      setPhase("estimating");
      const estimate = await estimateAttributes({ intakeId: draft.intakeId, coverPhotoId: cover });
      dispatch({ type: "estimate/set", estimate });
      dispatch({ type: "step/complete", step: 1, collapse: false });
    } catch (err) {
      if (!handleLostIntake(err)) setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setPhase(null);
    }
  }

  const hasPhotos = draft.photos.length > 0;
  const alreadyRated = draft.completedStep >= 1;
  const unrated = draft.photos.some((p) => !p.rating);

  return (
    <div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {draft.photos.map((photo) => (
          <PhotoCard
            key={photo.id}
            photo={photo}
            isCover={photo.id === draft.coverPhotoId}
            isSuggested={photo.id === draft.aiSuggestedCoverId}
            disabled={busy}
            onSelect={() => dispatch({ type: "photos/setCover", id: photo.id })}
            onRemove={draft.editingAnimalId ? undefined : () => handleRemove(photo)}
          />
        ))}

        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={busy}
          className="flex aspect-[4/3] flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 text-sm text-slate-600 transition hover:border-teal-400 hover:text-teal-700 disabled:opacity-60"
        >
          {phase === "uploading" ? <LoaderCircle className="size-5 animate-spin" /> : <Plus className="size-5" />}
          {phase === "uploading" ? "Uploading..." : "Add photo"}
        </button>
        <input ref={fileInputRef} type="file" accept="image/jpeg,image/png" multiple onChange={handleFilesSelected} className="hidden" />
      </div>

      {/* Relative comparison (no threshold needed) */}
      {draft.aiSuggestedCoverId && draft.photos.length > 1 && (
        <p className="mt-3 flex items-center gap-1 text-sm text-slate-600">
          {draft.coverPhotoId === draft.aiSuggestedCoverId
            ? "The cover is the highest-scoring photo in this upload."
            : "Another photo in this upload scored higher than the chosen cover."}
          <SourceBadge info={{ source: "rule", ruleId: "cover_highest_photo_score_v1", basedOn: "Pawpularity scores of this upload" }} label="cover suggestion" />
        </p>
      )}
      {hasPhotos && draft.photos.some((p) => p.rating) && (
        <p className="mt-1 text-xs text-slate-500">
          Scores estimate photo appeal on PetFinder.my (Malaysia) — not an adoption probability.
        </p>
      )}

      {/* General photo tips: not about any specific photo */}
      <div className="mt-4 rounded-lg border border-slate-200">
        <div className="flex items-center gap-1 px-4 py-2">
          <button
            type="button"
            onClick={() => setTipsOpen(!tipsOpen)}
            aria-expanded={tipsOpen}
            className="flex flex-1 items-center justify-between text-left text-sm font-medium text-slate-700"
          >
            Photo tips (general advice)
            {tipsOpen ? <ChevronUp className="size-4" /> : <ChevronDown className="size-4" />}
          </button>
          <SourceBadge info={{ source: "template", ruleId: PHOTO_TIPS_RULE_ID }} label="photo tips" note="General tips; not a judgment about the photos above." align="right" />
        </div>
        {tipsOpen && (
          <ul className="list-disc space-y-1 px-8 pb-3 text-sm text-slate-600">
            {PHOTO_TIPS.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        )}
      </div>

      {draft.editingAnimalId ? (
        <p className="mt-5 text-sm text-slate-500">
          New photos are added to the profile and scored as soon as they are uploaded. Click a photo to make it the cover; the
          cover change is saved with “Save changes”.
        </p>
      ) : (
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={handleRunModels}
          disabled={!hasPhotos || busy || !draft.intakeId}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {phase === "rating" || phase === "estimating" ? <LoaderCircle className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
          {phase === "rating"
            ? "Analyzing photos… (up to about 2 minutes)"
            : phase === "estimating"
              ? "Estimating breed… (up to about 2 minutes)"
              : alreadyRated && !unrated
                ? "Re-run photo rating & breed estimate"
                : "Rate photos & estimate breed"}
        </button>
        {!hasPhotos && <span className="text-sm text-slate-400">Add at least one photo to continue.</span>}
      </div>
      )}

      {error && (
        <p role="alert" className="mt-3 text-sm text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}
