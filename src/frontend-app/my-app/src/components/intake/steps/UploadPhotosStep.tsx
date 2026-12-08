// src/components/intake/steps/UploadPhotosStep.tsx
// Step 1: upload photos (BFF) + photo scores (Pawpularity) + breed model (cover photo).
// New Intake rates photos automatically right after each upload. The breed estimate runs
// automatically only the first time (it pre-fills species / breed and would overwrite staff
// edits); later, staff can re-run it from the current cover.

import { useEffect, useRef, useState, type ChangeEvent, type Dispatch } from "react";
import { ChevronDown, ChevronUp, LoaderCircle, Plus, Sparkles } from "lucide-react";
import type { IntakeDraft, IntakePhoto } from "@/types/intake";
import { bestPhotoId, type IntakeAction } from "@/lib/intakeReducer";
import { estimateAttributes, ratePhotos, uploadPhotos } from "@/services/intakeAi";
import { ApiError, deleteAnimalPhoto, deleteIntakePhoto, uploadAnimalPhoto } from "@/services/api";
import { PHOTO_TIPS } from "@/config/rules";
import PhotoCard from "@/components/intake/PhotoCard";

const MAX_BYTES = 8 * 1024 * 1024;

interface UploadPhotosStepProps {
  draft: IntakeDraft;
  dispatch: Dispatch<IntakeAction>;
  animalRevision?: number;
  onAnimalRevision: (revision?: number) => void;
  onAnimalCover?: (coverPhotoId: string | null) => void; // edit mode: cover saved on the server
}

export default function UploadPhotosStep({ draft, dispatch, animalRevision, onAnimalRevision, onAnimalCover }: UploadPhotosStepProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [phase, setPhase] = useState<null | "uploading" | "removing" | "rating" | "estimating">(null);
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
    if (draft.photos.length + files.length > 5) {
      setError("An intake can contain up to five photos.");
      return;
    }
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
        let revision = animalRevision;
        let hasCover = !!draft.coverPhotoId;
        for (const f of files) {
          const r = await uploadAnimalPhoto(draft.editingAnimalId, f, revision);
          revision = r.revision;
          onAnimalRevision(revision);
          // The server keeps the cover; only an animal without one gets this photo as its cover
          if (!hasCover) {
            onAnimalCover?.(r.photoId);
            hasCover = true;
          }
          dispatch({ type: "photos/add", photos: [{ id: r.photoId, fileName: f.name, previewUrl: r.photoUrl, rating: r.photoScore }] });
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Upload failed.");
      } finally {
        setPhase(null);
      }
      return;
    }
    let intakeId: string;
    let added: IntakePhoto[];
    try {
      const up = await uploadPhotos(draft.intakeId, files);
      intakeId = up.intakeId;
      if (intakeId !== draft.intakeId) dispatch({ type: "intake/set", intakeId });
      added = up.photos.map((p) => ({ id: p.photoId, fileName: p.fileName, previewUrl: p.url, rating: null }));
      dispatch({ type: "photos/add", photos: added });
    } catch (err) {
      if (!handleLostIntake(err)) setError(err instanceof Error ? err.message : "Upload failed.");
      setPhase(null);
      return;
    }
    // Rate the new photos right away; estimate the breed only if there is no estimate yet
    await runModels(intakeId, added.map((p) => p.id), !draft.estimate);
  }

  async function handleRemove(photo: IntakePhoto) {
    setError(null);
    // Existing animal: the photo is removed from the saved profile right away (like uploads)
    if (draft.editingAnimalId) {
      setPhase("removing");
      try {
        const r = await deleteAnimalPhoto(draft.editingAnimalId, photo.id, animalRevision);
        onAnimalRevision(r.revision);
        onAnimalCover?.(r.coverPhotoId);
        dispatch({ type: "photos/remove", id: photo.id });
        // The server picked the new cover (highest-scoring remaining photo)
        if (draft.coverPhotoId === photo.id && r.coverPhotoId) dispatch({ type: "photos/setCover", id: r.coverPhotoId });
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not remove the photo.");
      } finally {
        setPhase(null);
      }
      return;
    }
    try {
      if (draft.intakeId) await deleteIntakePhoto(draft.intakeId, photo.id);
      dispatch({ type: "photos/remove", id: photo.id });
    } catch (err) {
      if (!handleLostIntake(err)) setError(err instanceof Error ? err.message : "Could not remove the photo.");
    }
  }

  // ---------- Rating + breed model (two slow requests, run one after the other) ----------
  // photoIds: photos to rate (empty = nothing to rate); withEstimate: also run the breed model
  async function runModels(intakeId: string, photoIds: string[], withEstimate: boolean, coverId?: string) {
    setError(null);
    try {
      let cover = coverId ?? draft.coverPhotoId ?? photoIds[0];
      if (photoIds.length) {
        setPhase("rating");
        const rating = await ratePhotos({ intakeId, photos: photoIds.map((id) => ({ id, fileName: id })) });
        dispatch({ type: "photos/applyRatings", ratings: rating.ratings });
        // Best photo across all rated photos, not just this request. `draft` is from before this
        // upload, so add the new photo ids too.
        const known = new Map(draft.photos.map((p) => [p.id, p.rating]));
        const ids = [...new Set([...known.keys(), ...photoIds])];
        const best = bestPhotoId(ids.map((id) => ({ id, fileName: id, previewUrl: "", rating: rating.ratings[id] ?? known.get(id) ?? null })));
        cover = coverId ?? best ?? cover;
      }
      if (withEstimate && cover) {
        setPhase("estimating");
        const estimate = await estimateAttributes({ intakeId, coverPhotoId: cover });
        dispatch({ type: "estimate/set", estimate });
        dispatch({ type: "step/complete", step: 1, collapse: false });
      }
    } catch (err) {
      if (!handleLostIntake(err)) setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setPhase(null);
    }
  }

  // Rate only the photos that have no score yet. Never runs the breed model: a reopened draft
  // keeps the staff's species and breed, and the estimate would overwrite them.
  function rateUnrated() {
    const ids = draft.photos.filter((p) => !p.rating).map((p) => p.id);
    if (draft.intakeId && ids.length) void runModels(draft.intakeId, ids, false);
  }

  // A reopened draft can have photos without a score or without a breed estimate (e.g. saved
  // before they were kept, or a model call failed): fill them in once when the step opens. The
  // estimate runs only if staff have not filled in step 2 yet, since it overwrites species/breed.
  const autoRated = useRef(false);
  useEffect(() => {
    if (autoRated.current || draft.editingAnimalId || !draft.intakeId || !draft.photos.length) return;
    autoRated.current = true;
    const ids = draft.photos.filter((p) => !p.rating).map((p) => p.id);
    const withEstimate = !draft.estimate && !draft.attributes;
    if (ids.length || withEstimate) void runModels(draft.intakeId, ids, withEstimate);
    // Only on first render: later photos are rated right after their upload
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // After an error: rate whatever is still unrated, and estimate if there is no estimate yet
  function handleRetry() {
    if (!draft.intakeId) return;
    void runModels(draft.intakeId, draft.photos.filter((p) => !p.rating).map((p) => p.id), !draft.estimate);
  }

  const hasPhotos = draft.photos.length > 0;
  const unrated = draft.photos.some((p) => !p.rating);
  const needsWork = hasPhotos && (unrated || !draft.estimate);
  // The breed estimate was made from another photo than the current cover
  const estimatePhotoId = draft.estimate?.breedModel.photoId ?? null;
  const coverChanged = !!draft.estimate && !!draft.coverPhotoId && estimatePhotoId !== null && estimatePhotoId !== draft.coverPhotoId;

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
            onRemove={() => handleRemove(photo)}
          />
        ))}

        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={busy}
          // Same size as a photo tile: stretch to the row's height when photos exist; on its own, use
          // the photo tile's shape (4:3 image + one line for the score)
          className={
            "flex flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 text-sm text-slate-600 transition hover:border-teal-400 hover:text-teal-700 disabled:opacity-60 " +
            (hasPhotos ? "h-full min-h-32" : "aspect-[4/3.4]")
          }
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
        </div>
        {tipsOpen && (
          <ul className="list-disc space-y-1 px-8 pb-3 text-sm text-slate-600">
            {PHOTO_TIPS.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        )}
      </div>

      {phase === "removing" && (
        <p role="status" className="mt-5 inline-flex items-center gap-2 text-sm text-slate-600">
          <LoaderCircle className="size-4 animate-spin text-teal-600" />
          Removing photo… (a new cover is scored again, up to about 2 minutes)
        </p>
      )}

      {draft.editingAnimalId ? null : (
      <div className="mt-5 flex flex-wrap items-center gap-3 text-sm">
        {phase === "rating" || phase === "estimating" ? (
          <span role="status" className="inline-flex items-center gap-2 text-slate-600">
            <LoaderCircle className="size-4 animate-spin text-teal-600" />
            {phase === "rating" ? "Rating photos… (up to about 2 minutes)" : "Estimating breed from the cover photo… (up to about 2 minutes)"}
          </span>
        ) : !hasPhotos ? (
          <span className="text-slate-400">Add photos: they are rated automatically, and the breed is estimated from the best one.</span>
        ) : error && needsWork ? (
          <button
            type="button"
            onClick={handleRetry}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 font-semibold text-white transition hover:bg-teal-700"
          >
            <Sparkles className="size-4" /> Try again
          </button>
        ) : unrated ? (
          <button
            type="button"
            onClick={rateUnrated}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 font-semibold text-white transition hover:bg-teal-700"
          >
            <Sparkles className="size-4" /> Rate photos
          </button>
        ) : !draft.estimate && draft.coverPhotoId ? (
          // No estimate (e.g. a reopened draft): run it from the cover; this also unlocks step 2
          <button
            type="button"
            onClick={() => draft.intakeId && draft.coverPhotoId && void runModels(draft.intakeId, [], true, draft.coverPhotoId)}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 font-semibold text-white transition hover:bg-teal-700"
          >
            <Sparkles className="size-4" /> Estimate breed from cover
          </button>
        ) : coverChanged ? (
          <button
            type="button"
            onClick={() => draft.intakeId && draft.coverPhotoId && void runModels(draft.intakeId, [], true, draft.coverPhotoId)}
            className="inline-flex items-center gap-1.5 font-medium text-teal-700 underline underline-offset-2"
          >
            <Sparkles className="size-4" /> Re-estimate breed from this cover
          </button>
        ) : null}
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
