// src/pages/NewIntakePage.tsx — /intake/new
// On first load, continue a saved draft if there is one, otherwise start a new one.
// Mock mode: the mock BFF lives in page memory and starts empty on every page load, so a saved
// draft's intake (and its photos) can no longer exist there. Drop them up front and say why,
// instead of failing later with "intake not found" on publish.

import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import IntakeEditor from "@/components/intake/IntakeEditor";
import { bestPhotoId, createInitialState, createStateFromDraft } from "@/lib/intakeReducer";
import { loadDraft } from "@/lib/draftStorage";
import { USE_MOCK } from "@/config/env";
import { getIntakePhotos, getSharedDraft, type SharedDraft } from "@/services/api";
import { useSession } from "@/lib/session";

const STALE_PHOTOS_NOTICE =
  "Your saved draft was restored. Mock data resets when the page reloads, so its photos are gone: add them again in step 1. Your other details are kept.";

export default function NewIntakePage() {
  const [params] = useSearchParams();
  const workspaceId = useSession()?.staff.workspaceId;
  const shared = Boolean(!USE_MOCK && workspaceId && workspaceId !== "legacy");
  const id = params.get("draft");
  if (shared && id) return <SharedIntake key={id} id={id} />;
  if (shared) return <IntakeEditor mode="new" initialState={createInitialState()} sharedVersion={0} />;
  return <LocalIntake />;
}

function SharedIntake({ id }: { id: string }) {
  const [result, setResult] = useState<SharedDraft | Error>();
  useEffect(() => {
    let active = true;
    getSharedDraft(id).then(
      (draft) => { if (active) setResult(draft); },
      (error: Error) => { if (active) setResult(error); },
    );
    return () => { active = false; };
  }, [id]);

  if (!result) return <p className="p-6" role="status">Loading shared draft…</p>;
  if (result instanceof Error) return <div className="p-6" role="alert">
    <p>{result.message}</p><Link className="underline" to="/workspace">Back to shared drafts</Link>
  </div>;
  const initial = createInitialState().draft;
  const photos = result.photos.map((photo) => ({
    id: photo.photoId, fileName: photo.fileName, previewUrl: photo.url, rating: photo.photoScore ?? null,
  }));
  return <IntakeEditor mode="new" sharedVersion={result.version} initialState={createStateFromDraft({
    ...initial, ...result.fields, intakeId: id, photos,
    // Model results the BFF kept: the breed estimate, and the highest-scoring photo as the suggestion
    estimate: result.estimate ?? null,
    aiSuggestedCoverId: bestPhotoId(photos),
    coverPhotoId: photos.some((p) => p.id === result.fields.coverPhotoId) ? result.fields.coverPhotoId! : photos[0]?.id ?? null,
  })} />;
}

function LocalIntake() {
  const [saved] = useState(loadDraft);
  const intakeId = !USE_MOCK && !saved?.editingAnimalId ? saved?.intakeId : null;
  const [remote, setRemote] = useState<Awaited<ReturnType<typeof getIntakePhotos>> | "error" | null>(null);

  useEffect(() => {
    if (!intakeId) return;
    let active = true;
    getIntakePhotos(intakeId).then(
      (data) => { if (active) setRemote(data); },
      () => { if (active) setRemote("error"); },
    );
    return () => { active = false; };
  }, [intakeId]);

  if (intakeId && !remote) return <p className="p-6" role="status">Restoring intake photos…</p>;
  const start = (() => {
    if (!saved || saved.editingAnimalId) return { state: createInitialState(), notice: undefined };
    if (USE_MOCK && saved.intakeId) {
      const draft = { ...saved, intakeId: null, photos: [], coverPhotoId: null, aiSuggestedCoverId: null };
      return { state: { ...createStateFromDraft(draft), expandedSteps: [1] }, notice: STALE_PHOTOS_NOTICE };
    }
    if (remote === "error") {
      return { state: createStateFromDraft(saved), notice: "Saved photo previews could not be refreshed. Reload to retry." };
    }
    if (remote) {
      const photos = remote.photos.map((item) => ({
        id: item.photoId, fileName: item.fileName, previewUrl: item.url,
        rating: saved.photos.find((photo) => photo.id === item.photoId)?.rating ?? item.photoScore ?? null,
      }));
      const coverPhotoId = photos.some((photo) => photo.id === saved.coverPhotoId) ? saved.coverPhotoId : null;
      return { state: createStateFromDraft({ ...saved, photos, coverPhotoId }), notice: undefined };
    }
    return { state: createStateFromDraft(saved), notice: undefined };
  })();
  return <IntakeEditor mode="new" initialState={start.state} notice={start.notice} />;
}
