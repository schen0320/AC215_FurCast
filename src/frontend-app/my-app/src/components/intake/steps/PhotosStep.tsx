// src/components/intake/steps/PhotosStep.tsx
// Step 5 (after registration): upload photos one by one (POST /animals/{id}/photos).
// Each upload runs breed identification and the Pawpularity photo score on the server.

import { useRef, useState } from "react";
import { LoaderCircle, Plus } from "lucide-react";
import { api, ApiError } from "@/api";
import type { Photo } from "@/api/types";
import AnimalPhoto from "@/components/common/AnimalPhoto";
import PredictionValue from "@/components/predictions/PredictionValue";
import { displayBreedTop1, displayPhotoScore } from "@/lib/predictionDisplay";
import { appendAction } from "@/lib/staffNotes";

interface Props {
  animalId: string;
  name: string;
  onOpenAnimal: () => void;
  onStartNew: () => void;
}

export default function PhotosStep({ animalId, name, onOpenAnimal, onStartNew }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [pending, setPending] = useState<string | null>(null); // file name being uploaded
  const [errors, setErrors] = useState<string[]>([]);

  async function uploadAll(files: File[]) {
    setErrors([]);
    for (const file of files) {
      setPending(file.name);
      try {
        const photo = await api.uploadPhoto(animalId, file); // one at a time (server runs models serially)
        setPhotos((ps) => [...ps, photo]);
        appendAction(animalId, "Photo uploaded");
      } catch (err) {
        const msg = err instanceof ApiError ? err.message : "Upload failed.";
        setErrors((es) => [...es, `${file.name}: ${msg}`]);
      }
    }
    setPending(null);
  }

  return (
    <div>
      <p className="text-sm text-slate-500">
        JPEG or PNG, up to 8 MB each. The first photo becomes the cover. Photos are scored for breed candidates and photo
        appeal (Pawpularity, PetFinder.my population) — neither is an adoption prediction.
      </p>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {photos.map((ph) => (
          <div key={ph.photo_id} className="flex gap-3 rounded-xl border border-slate-200 p-3">
            <AnimalPhoto src={ph.url} name={name} className="size-20 shrink-0 rounded-lg" />
            <div className="min-w-0 space-y-2 text-sm">
              <div>
                <div className="text-xs uppercase tracking-wide text-slate-400">Photo score</div>
                <PredictionValue display={displayPhotoScore(ph.photo_score)} />
              </div>
              <div>
                <div className="text-xs uppercase tracking-wide text-slate-400">Breed (top candidate)</div>
                <PredictionValue display={displayBreedTop1(ph.breed)} />
              </div>
            </div>
          </div>
        ))}
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={pending !== null}
          className="flex min-h-26 flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-600 transition hover:border-teal-400 hover:text-teal-700 disabled:opacity-60"
        >
          {pending ? <LoaderCircle className="size-5 animate-spin" /> : <Plus className="size-5" />}
          {pending ? `Uploading ${pending}… (can take a few minutes)` : "Add photos"}
        </button>
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png"
          multiple
          className="hidden"
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            e.target.value = "";
            if (files.length) void uploadAll(files);
          }}
        />
      </div>

      {errors.length > 0 && (
        <ul role="alert" className="mt-3 space-y-1 text-sm text-red-600">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}

      <div className="mt-5 flex gap-3">
        <button type="button" onClick={onOpenAnimal} disabled={pending !== null} className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:bg-slate-300">
          Open {name}'s page
        </button>
        <button type="button" onClick={onStartNew} disabled={pending !== null} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">
          Start new intake
        </button>
      </div>
    </div>
  );
}
