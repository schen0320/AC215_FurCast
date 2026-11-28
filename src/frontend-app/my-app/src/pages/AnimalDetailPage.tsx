// src/pages/AnimalDetailPage.tsx
// /animals/:animalId — intake record (model inputs), photos, the four model cards,
// profile fields and the prototype staff notes.

import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { ArrowLeft, LoaderCircle, RefreshCw } from "lucide-react";
import { api, ApiError } from "@/api";
import type { Animal, AnimalUpdate, Profile } from "@/api/types";
import { useApiQuery } from "@/hooks/useApiQuery";
import { usePersistentState } from "@/hooks/usePersistentState";
import PhotoGallery from "@/components/detail/PhotoGallery";
import PredictionCards from "@/components/detail/PredictionCards";
import StaffNotesPanel from "@/components/detail/StaffNotesPanel";
import { inputClass } from "@/components/intake/formFields";
import { EMPTY_NOTES, logAction, notesKey, type StaffNotes } from "@/lib/staffNotes";
import { formatAgeDays, formatShortDate } from "@/lib/format";
import { todayInChicago } from "@/lib/chicagoDate";
import { DISCLAIMER } from "@/lib/modelCopy";
import { VACCINATION_LABELS, YES_NO_UNKNOWN_LABELS } from "@/lib/intake";

function errorMessage(err: unknown): string {
  if (err instanceof ApiError && err.fields.length) return `${err.message} (${err.fields.join(", ")})`;
  return err instanceof Error ? err.message : "Something went wrong.";
}

export default function AnimalDetailPage() {
  const { animalId = "" } = useParams();
  const query = useApiQuery(() => api.getAnimal(animalId), animalId);

  if (query.error) {
    const notFound = query.error instanceof ApiError && query.error.status === 404;
    return (
      <main className="flex flex-1 flex-col items-center justify-center gap-3 bg-slate-50">
        <p className="text-slate-700">{notFound ? "Animal not found." : `Could not load animal: ${query.error.message}`}</p>
        <Link to="/" className="text-sm font-medium text-teal-700 underline underline-offset-2">
          Back to Dashboard
        </Link>
      </main>
    );
  }
  if (!query.data) {
    return (
      <main className="flex flex-1 items-center justify-center bg-slate-50 text-slate-500">
        <LoaderCircle className="mr-2 size-5 animate-spin" /> Loading…
      </main>
    );
  }
  // key: remount per animal so local notes state is per animal
  return <AnimalDetail key={animalId} animal={query.data} onChange={query.setData} onReload={query.reload} />;
}

function AnimalDetail({
  animal,
  onChange,
  onReload,
}: {
  animal: Animal;
  onChange: (a: Animal) => void;
  onReload: () => void;
}) {
  const [notes, setNotes] = usePersistentState<StaffNotes>(notesKey(animal.animal_id), EMPTY_NOTES);
  const [busy, setBusy] = useState<null | "rescore" | "upload" | "update">(null);
  const [error, setError] = useState<string | null>(null);
  const [exitDate, setExitDate] = useState<string | null>(null); // non-null = exit form open
  const inCare = animal.status === "in_care";
  const log = (text: string) => setNotes((n) => logAction(n, text));

  async function run<T>(kind: "rescore" | "upload" | "update", fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(kind);
    setError(null);
    try {
      return await fn();
    } catch (err) {
      setError(errorMessage(err));
      return undefined;
    } finally {
      setBusy(null);
    }
  }

  async function patch(body: AnimalUpdate, description: string) {
    const updated = await run("update", () => api.updateAnimal(animal.animal_id, body));
    if (updated) {
      onChange(updated);
      log(description);
    }
  }

  async function handleUpload(file: File) {
    const photo = await run("upload", () => api.uploadPhoto(animal.animal_id, file));
    if (photo) {
      log("Photo uploaded");
      onReload(); // cover / predictions may change
    }
  }

  async function handleDelete(photoId: string) {
    if (!window.confirm("Delete this photo?")) return;
    const ok = await run("update", () => api.deletePhoto(animal.animal_id, photoId).then(() => true));
    if (ok) {
      log("Photo deleted");
      onReload();
    }
  }

  async function handleRescore() {
    const updated = await run("rescore", () => api.rescore(animal.animal_id));
    if (updated) {
      onChange(updated);
      log("Requested re-scoring");
    }
  }

  const profile: Profile = animal.profile ?? {};

  return (
    <main className="flex-1 overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl px-10 py-8">
        <Link to="/" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
          <ArrowLeft className="size-4" /> Dashboard
        </Link>

        {/* ---------- Header ---------- */}
        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-slate-900">{animal.name}</h1>
            <p className="mt-1 text-slate-500">
              ID {animal.animal_id} • {animal.intake.species} •{" "}
              {inCare ? (
                <>Day {animal.days_in_shelter} in shelter</>
              ) : (
                <>
                  Exited {animal.exit_date && formatShortDate(animal.exit_date)} after {animal.days_in_shelter} days
                </>
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex cursor-pointer items-center gap-2 text-sm font-medium text-teal-700">
              <input
                type="checkbox"
                className="size-4 accent-teal-600"
                checked={!!profile.is_featured_on_homepage}
                disabled={busy !== null}
                onChange={(e) =>
                  patch(
                    { profile: { is_featured_on_homepage: e.target.checked } },
                    e.target.checked ? "Featured on homepage" : "Removed from homepage"
                  )
                }
              />
              Feature on homepage
            </label>
            {inCare && (
              <button
                type="button"
                onClick={() => setExitDate(todayInChicago())}
                disabled={busy !== null}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Mark as exited
              </button>
            )}
            <button
              type="button"
              onClick={handleRescore}
              disabled={busy !== null || !inCare}
              title={inCare ? "Ask the server to recompute predictions" : "Not available after exit"}
              className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-3 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {busy === "rescore" ? <LoaderCircle className="size-4 animate-spin" /> : <RefreshCw className="size-4" />}
              {busy === "rescore" ? "Re-scoring…" : "Re-score"}
            </button>
          </div>
        </div>

        {exitDate !== null && (
          <form
            className="mt-4 flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4"
            onSubmit={(e) => {
              e.preventDefault();
              patch({ status: "exited", exit_date: exitDate }, `Marked as exited (${exitDate})`).then(() =>
                setExitDate(null)
              );
            }}
          >
            <label className="block text-sm">
              <span className="mb-1 block font-medium text-slate-700">Exit date</span>
              <input
                type="date"
                value={exitDate}
                min={animal.intake_date}
                max={todayInChicago()}
                onChange={(e) => setExitDate(e.target.value)}
                className={inputClass}
              />
            </label>
            <button type="submit" className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-900">
              Confirm exit
            </button>
            <button type="button" onClick={() => setExitDate(null)} className="px-2 py-2 text-sm text-slate-500 hover:text-slate-800">
              Cancel
            </button>
            <p className="w-full text-xs text-slate-500">
              After exit, predictions are no longer computed; the last results are kept for reference. Exit reason is
              not recorded yet (contract TBD).
            </p>
          </form>
        )}

        {error && (
          <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </p>
        )}

        <div className="mt-6 grid gap-6 lg:grid-cols-[340px_1fr]">
          {/* ---------- Left column ---------- */}
          <div className="space-y-6">
            <PhotoGallery
              name={animal.name}
              photos={animal.photos}
              coverId={animal.cover_photo_id}
              uploading={busy === "upload"}
              disabled={busy !== null}
              onUpload={handleUpload}
              onSetCover={(id) => id !== animal.cover_photo_id && patch({ cover_photo_id: id }, "Changed cover photo")}
              onDelete={handleDelete}
            />
            <IntakeRecordCard animal={animal} />
          </div>

          {/* ---------- Right column ---------- */}
          <div className="space-y-6">
            <PredictionCards animal={animal} />
            <p className="text-xs text-slate-400">{DISCLAIMER}</p>
            <div className="grid gap-6 lg:grid-cols-2">
              <ProfileCard profile={profile} />
              <StaffNotesPanel animalName={animal.name} notes={notes} onChange={setNotes} />
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}

// ---------- Intake record (the Austin model inputs) ----------

function IntakeRecordCard({ animal }: { animal: Animal }) {
  const i = animal.intake;
  const unknown = <span className="text-slate-400">Unknown</span>;
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-700">Intake record</h3>
      <p className="mt-1 text-xs text-slate-400">These fields are the inputs to the Austin models.</p>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Item label="Species">{i.species}</Item>
        <Item label="Intake type">{i.intake_type ?? unknown}</Item>
        <Item label="Intake condition">{i.intake_condition ?? unknown}</Item>
        <Item label="Sex at intake">{i.sex_at_intake ?? unknown}</Item>
        <Item label="Breed at intake">{i.breed_at_intake ?? unknown}</Item>
        <Item label="Color at intake">{i.color_at_intake ?? unknown}</Item>
        <Item label="Age at intake">{i.age_days_approx === null ? unknown : formatAgeDays(i.age_days_approx)}</Item>
        <Item label="Intake date">{formatShortDate(animal.intake_date)}</Item>
        <Item label="Intake month">{animal.intake_month}</Item>
        <Item label="Days in shelter">{animal.days_in_shelter}</Item>
      </dl>
      <p className="mt-3 text-xs text-slate-400">Episode {animal.episode_id}</p>
    </section>
  );
}

function ProfileCard({ profile }: { profile: Profile }) {
  const yn = (v: Profile["good_with_kids"]) => (v ? YES_NO_UNKNOWN_LABELS[v] : "—");
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-700">Profile</h3>
      <p className="mt-1 text-xs text-slate-400">Staff-entered; not used by any model.</p>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Item label="Spayed / neutered">
          {profile.spayed_neutered == null ? "—" : profile.spayed_neutered ? "Yes" : "No"}
        </Item>
        <Item label="Vaccination">{profile.vaccination ? VACCINATION_LABELS[profile.vaccination] : "—"}</Item>
        <Item label="Good with kids">{yn(profile.good_with_kids)}</Item>
        <Item label="Good with dogs">{yn(profile.good_with_dogs)}</Item>
        <Item label="Good with cats">{yn(profile.good_with_cats)}</Item>
        <Item label="Special needs">{profile.special_needs || "—"}</Item>
      </dl>
      {profile.behavior_notes && (
        <Item label="Behavior notes" className="mt-3">
          {profile.behavior_notes}
        </Item>
      )}
      {profile.description && (
        <Item label="Description" className="mt-3">
          <span className="whitespace-pre-line">{profile.description}</span>
        </Item>
      )}
    </section>
  );
}

function Item({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={className}>
      <dt className="text-xs uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="mt-0.5 text-slate-800">{children}</dd>
    </div>
  );
}
