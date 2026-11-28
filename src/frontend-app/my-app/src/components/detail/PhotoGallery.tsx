// src/components/detail/PhotoGallery.tsx
// Cover photo + thumbnails; upload (POST /animals/{id}/photos), set cover (PATCH), delete.

import { useRef } from "react";
import { Camera, LoaderCircle, Star, X } from "lucide-react";
import type { Photo } from "@/api/types";
import AnimalPhoto from "@/components/common/AnimalPhoto";

const ACCEPTED_TYPES = "image/jpeg,image/png";

interface PhotoGalleryProps {
  name: string;
  photos: Photo[];
  coverId: string | null;
  uploading: boolean;
  disabled?: boolean;
  onUpload: (file: File) => void;
  onSetCover: (photoId: string) => void;
  onDelete: (photoId: string) => void;
}

export default function PhotoGallery(props: PhotoGalleryProps) {
  const input = useRef<HTMLInputElement>(null);
  const cover = props.photos.find((p) => p.photo_id === props.coverId) ?? null;

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <div className="relative">
        {cover ? (
          <AnimalPhoto key={cover.photo_id} src={cover.url} name={props.name} className="aspect-[4/3] w-full rounded-xl text-5xl" />
        ) : (
          <div className="flex aspect-[4/3] w-full items-center justify-center rounded-xl bg-slate-100 text-sm text-slate-400">
            No photo yet
          </div>
        )}
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={props.uploading || props.disabled}
          className="absolute bottom-3 right-3 flex items-center gap-2 rounded-lg bg-white px-3 py-2 text-sm font-medium text-slate-900 shadow hover:bg-slate-50 disabled:opacity-60"
        >
          {props.uploading ? <LoaderCircle className="size-4 animate-spin" /> : <Camera className="size-4" />}
          {props.uploading ? "Uploading & scoring…" : "Upload photo"}
        </button>
        <input
          ref={input}
          type="file"
          accept={ACCEPTED_TYPES}
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) props.onUpload(file);
          }}
        />
      </div>

      {props.uploading && (
        <p className="mt-2 text-xs text-slate-500">
          Breed and photo models run one after the other on the server; this can take a few minutes.
        </p>
      )}

      {props.photos.length > 1 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {props.photos.map((ph) => {
            const isCover = ph.photo_id === props.coverId;
            return (
              <div key={ph.photo_id} className="group relative">
                <button
                  type="button"
                  onClick={() => props.onSetCover(ph.photo_id)}
                  aria-pressed={isCover}
                  title={isCover ? "Cover photo" : "Set as cover"}
                  className={"overflow-hidden rounded-lg border-2 " + (isCover ? "border-teal-500" : "border-transparent hover:border-slate-300")}
                >
                  <AnimalPhoto src={ph.url} name={props.name} className="size-16" />
                </button>
                {isCover && <Star className="pointer-events-none absolute left-1 top-1 size-3.5 fill-teal-500 text-teal-500" />}
                <button
                  type="button"
                  onClick={() => props.onDelete(ph.photo_id)}
                  aria-label="Delete photo"
                  className="absolute -right-1.5 -top-1.5 rounded-full bg-white p-0.5 text-slate-500 opacity-0 shadow transition hover:text-red-600 focus:opacity-100 group-hover:opacity-100"
                >
                  <X className="size-3" />
                </button>
              </div>
            );
          })}
        </div>
      )}
      {props.photos.length === 1 && (
        <button
          type="button"
          onClick={() => props.onDelete(props.photos[0].photo_id)}
          className="mt-2 text-xs text-slate-400 underline underline-offset-2 hover:text-red-600"
        >
          Delete photo
        </button>
      )}
      <p className="mt-2 text-xs text-slate-400">JPEG or PNG, up to 8 MB. The cover photo is used for the photo score and breed.</p>
    </section>
  );
}
