// src/components/detail/AnimalDetailPanel.tsx
// Right-hand detail panel: GET /animals/{id}. Suggestions (check / dismiss / add) and the cover
// photo call the BFF; editing and photo changes happen on the Edit profile page. Outcome and
// hold are recorded through AnimalStatusDialog; a past animal's outcome can be changed there, and
// the button next to its name reverts the exit (back on the dashboard, in care).

import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { History, LoaderCircle, Pencil, Plus, Undo2, X } from "lucide-react";
import type { Animal, AnimalUpdate, Suggestion, SuggestionStatus } from "@/types/api";
import {
  ApiError,
  addSuggestion,
  getAnimal,
  updateAnimal,
  updateSuggestion,
} from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { formatAnimalId, formatShortDate } from "@/lib/format";
import { displayAdoption, displayPhotoScore, displayRemaining, formatOxfordBreed, formatPercent } from "@/lib/predictionDisplay";
import { highestScoringPhoto } from "@/lib/rules";
import { AGE_GROUP_NOTE, AGE_GROUP_RULE_ID } from "@/config/rules";
import { EXIT_REASON_LABELS, HOLD_REASON_LABELS } from "@/lib/animalStatus";
import AnimalStatusDialog from "@/components/detail/AnimalStatusDialog";
import { useConfirm } from "@/hooks/useConfirm";
import AnimalPhoto from "@/components/common/AnimalPhoto";
import PredictionValue from "@/components/common/PredictionValue";
import SourceBadge from "@/components/common/SourceBadge";

interface AnimalDetailPanelProps {
  animalId: string;
  onClose: () => void;
  onChanged: () => void; // tell the dashboard to refresh its list / summary
}

export default function AnimalDetailPanel({ animalId, onClose, onChanged }: AnimalDetailPanelProps) {
  const q = useApiQuery(() => getAnimal(animalId), animalId);
  // The panel slides out, then the dashboard removes it. Tied to the animal so that opening
  // another row while it slides out shows that animal instead of closing.
  const [closingId, setClosingId] = useState<string | null>(null);
  const closing = closingId === animalId;

  function close() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) onClose();
    else setClosingId(animalId);
  }

  return (
    <aside
      className={
        "relative w-[400px] shrink-0 overflow-y-auto border-l border-slate-200 bg-white px-6 py-8 motion-reduce:animate-none " +
        (closing ? "pointer-events-none animate-slide-out-right" : "animate-slide-in-right")
      }
      onAnimationEnd={(e) => {
        if (closing && e.target === e.currentTarget) onClose();
      }}
    >
      {/* Close button sits on the same line as the animal's name (name row: 32px tall, starts at 32px) */}
      <button
        type="button"
        onClick={close}
        aria-label="Close panel"
        className="absolute right-4 top-[30px] rounded-full p-2 text-slate-500 hover:bg-slate-100"
      >
        <X className="size-5" />
      </button>
      {q.error ? (
        <p role="alert" className="text-sm text-red-600">
          Could not load this animal: {q.error.message}{" "}
          <button onClick={q.reload} className="underline">
            Retry
          </button>
        </p>
      ) : !q.data || q.data.id !== animalId ? (
        <p className="flex items-center gap-2 text-sm text-slate-500">
          <LoaderCircle className="size-4 animate-spin" /> Loading…
        </p>
      ) : (
        // key: reset local state (inputs, errors) when switching animals
        <PanelBody key={q.data.id} animal={q.data} setAnimal={q.setData} reload={q.reload} onChanged={onChanged} onClose={close} />
      )}
    </aside>
  );
}

function PanelBody({
  animal,
  setAnimal,
  reload,
  onChanged,
  onClose,
}: {
  animal: Animal;
  setAnimal: (a: Animal) => void;
  reload: () => void;
  onChanged: () => void;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [newSuggestion, setNewSuggestion] = useState("");
  const [dialog, setDialog] = useState<"outcome" | "editOutcome" | "hold" | null>(null);
  const [confirm, confirmDialog] = useConfirm();
  const exited = animal.status === "exited";
  const p = animal.predictions;
  const d = animal.daysInShelter;

  const visibleSuggestions = animal.suggestions.filter((s) => s.status !== "dismissed");
  const cover = animal.photos.find((ph) => ph.photoId === animal.coverPhotoId) ?? null;
  const scored = animal.photos.filter((ph) => ph.photoScore.status === "ok");
  const best = highestScoringPhoto(scored.map((ph) => ({ id: ph.photoId, score: ph.photoScore.displayScore })));
  const top = p.breed.predictions?.[0];

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  // Check / uncheck / dismiss: PATCH with expectedStatus so a change made by someone else returns 409
  async function handleSuggestionChange(s: Suggestion, status: SuggestionStatus) {
    setError(null);
    try {
      await updateSuggestion(animal.id, s.id, status, s.status);
      reload();
      onChanged();
    } catch (e) {
      if (e instanceof ApiError && e.code === "SUGGESTION_CONFLICT") {
        setError(`${e.message} The list has been refreshed.`);
        reload();
      } else setError(e instanceof Error ? e.message : "Could not update the suggestion.");
    }
  }

  // Outcome / hold: same PATCH as other edits; errors are shown by the caller (dialog or panel)
  async function saveStatus(body: AnimalUpdate) {
    setAnimal(await updateAnimal(animal.id, body, animal.revision));
    onChanged();
  }

  return (
    <div>
      {confirmDialog}
      {dialog && (
        <AnimalStatusDialog
          mode={dialog}
          animal={animal}
          // A recorded outcome moves the animal to Past animals: close the panel as well
          onSubmit={dialog === "outcome" ? async (body) => { await saveStatus(body); onClose(); } : saveStatus}
          onClose={() => setDialog(null)}
        />
      )}
      {/* ---------- Header ---------- */}
      <div className="flex items-center gap-1.5 pr-10">
        <h2 className="text-2xl font-bold text-slate-900">{animal.name}</h2>
        {!exited && <Link
          to={`/animals/${encodeURIComponent(animal.id)}/edit`}
          aria-label={`Edit ${animal.name}`}
          title="Edit profile"
          className="shrink-0 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
        >
          <Pencil className="size-4" />
        </Link>}
        {exited && (
          <button
            type="button"
            disabled={busy}
            onClick={async () => {
              const ok = await confirm({
                title: `Revert ${animal.name} to the dashboard?`,
                message: `${animal.name} is back in care. The recorded outcome and exit date are cleared, and predictions resume.`,
                confirmLabel: "Revert to dashboard",
              });
              // The animal leaves Past animals, so close the panel; on an error it stays open to show it
              if (ok) run(async () => {
                await saveStatus({ status: "in_care" });
                onClose();
              });
            }}
            aria-label={`Revert ${animal.name} to dashboard`}
            title="Revert to dashboard (still in care)"
            className="shrink-0 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-40"
          >
            <Undo2 className="size-4" />
          </button>
        )}
      </div>
      <p className="mt-0.5 text-sm text-slate-500">
        <span title={`ID ${animal.id}`}>ID: #{formatAnimalId(animal.id)}</span> • {d} days in shelter
      </p>
      <p className="mt-1 flex items-center gap-1 text-sm text-slate-500">
        {/* Staff marked the animal as mixed: show only "Mixed" instead of the breed name */}
        {animal.species} • {animal.isMixed ? "Mixed" : animal.breed ?? "Breed unknown"} / {animal.ageGroup ?? "Age unknown"}
        {animal.ageGroup && (
          <SourceBadge
            info={animal.ageGroupSource === "staff" ? { source: "staff" } : { source: "rule", ruleId: AGE_GROUP_RULE_ID }}
            label="age group"
            note={AGE_GROUP_NOTE}
          />
        )}
      </p>

      {/* ---------- Outcome / adoption hold ---------- */}
      {exited ? (
        <div className="mt-3 flex items-start justify-between gap-2 rounded-lg bg-slate-100 px-4 py-3 text-sm text-slate-700">
          <p>
            <span className="font-semibold">{animal.exitReason ? EXIT_REASON_LABELS[animal.exitReason] : "Left the shelter"}</span>
            {animal.exitDate && ` on ${formatShortDate(animal.exitDate)}`}
          </p>
          <button
            type="button"
            onClick={() => setDialog("editOutcome")}
            aria-label={`Change outcome for ${animal.name}`}
            title="Change or revert outcome"
            className="-my-1 shrink-0 rounded-md p-1.5 text-slate-500 hover:bg-slate-200 hover:text-slate-800"
          >
            <Pencil className="size-4" />
          </button>
        </div>
      ) : (
        <>
          {animal.hold && (
            <div className="mt-3 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
              <div className="flex items-start justify-between gap-2">
                <span>
                  <span className="font-semibold">On hold: {HOLD_REASON_LABELS[animal.hold.reason]}</span> · since {formatShortDate(animal.hold.since)}
                </span>
                <button
                  disabled={busy}
                  onClick={() => run(() => saveStatus({ hold: null }))}
                  className="shrink-0 text-xs font-semibold text-amber-800 underline underline-offset-2 hover:text-amber-950"
                >
                  Release hold
                </button>
              </div>
              {animal.hold.note && <p className="mt-1 text-amber-800">{animal.hold.note}</p>}
            </div>
          )}
          <div className="mt-3 flex gap-2">
            <button
              onClick={() => setDialog("outcome")}
              className="rounded-lg bg-teal-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-teal-700"
            >
              Record outcome
            </button>
            {!animal.hold && (
              <button onClick={() => setDialog("hold")} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
                Put on hold
              </button>
            )}
          </div>
        </>
      )}

      {/* ---------- Photo ---------- */}
      <div className="mt-5">
        <AnimalPhoto key={animal.photoUrl ?? "none"} src={animal.photoUrl} name={animal.name} className="aspect-[4/3] w-full rounded-2xl text-5xl" />
      </div>
      {animal.photos.length > 1 && (
        <div className="mt-2 flex flex-wrap gap-2" aria-label="Photos">
          {animal.photos.map((ph) => (
            <button
              key={ph.photoId}
              disabled={busy || exited || ph.photoId === animal.coverPhotoId}
              onClick={() =>
                run(async () => {
                  setAnimal(await updateAnimal(animal.id, { coverPhotoId: ph.photoId }, animal.revision));
                  onChanged();
                })
              }
              title={ph.photoId === animal.coverPhotoId ? "Cover photo" : "Set as cover"}
              aria-label={ph.photoId === animal.coverPhotoId ? "Current cover photo" : "Set this photo as cover"}
              className={"overflow-hidden rounded-md border-2 " + (ph.photoId === animal.coverPhotoId ? "border-teal-500" : "border-transparent hover:border-slate-300")}
            >
              <AnimalPhoto src={ph.url} name={animal.name} className="size-12" />
            </button>
          ))}
        </div>
      )}

      {/* ---------- Photo score (Pawpularity) ---------- */}
      <div className="mt-5 rounded-xl bg-slate-50 p-5">
        <div className="flex items-start justify-between gap-3">
          <SectionTitle>Photo score</SectionTitle>
          <PredictionValue
            display={displayPhotoScore(p.photoScore)}
            sourceInfo={p.photoScore.sourceInfo}
            label="photo score"
            note={p.photoScore.meaning ?? undefined}
            align="right"
          />
        </div>
        {/* Relative comparison between this animal's photos: no threshold needed */}
        {scored.length >= 2 && cover && (
          <p className="mt-2 text-sm text-slate-600">
            {best === cover.photoId
              ? `This cover is the highest-scoring of ${scored.length} photos.`
              : "Another photo scored higher than this cover (see suggestions)."}
          </p>
        )}
      </div>

      {/* ---------- Adoption in the next 30 days ---------- */}
      <div className="mt-7">
        <SectionTitle>Adoption in the next 30 days</SectionTitle>
        <div className="mt-1">
          <PredictionValue size="lg" display={displayAdoption(p.adoption30d, d)} sourceInfo={p.adoption30d.sourceInfo} label="adoption probability" />
        </div>
      </div>

      {/* ---------- Estimated remaining stay ---------- */}
      <div className="mt-6">
        <SectionTitle>Estimated stay</SectionTitle>
        <div className="mt-1">
          <PredictionValue
            size="lg"
            display={displayRemaining(p.remainingStay, d)}
            sourceInfo={p.remainingStay.sourceInfo}
            label="remaining stay"
          />
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-500">
          Estimate is a projection of potential stay based on historical shelter data. Many individual factors aren't captured by the model.
        </p>
      </div>

      {/* ---------- Breed ---------- */}
      {top && (
        <div className="mt-6 text-sm">
          <SectionTitle>Breed</SectionTitle>
          <div className="mt-1 flex items-center gap-1 text-slate-700">
            {formatOxfordBreed(top.breed)} {formatPercent(top.probability)}
            <SourceBadge
              info={p.breed.sourceInfo}
              label="breed"
              note="Top candidate of the breed model (Oxford-IIIT, 37 classes). The score is not proof of ancestry."
            />
          </div>
          {p.breed.assessment?.isUncertain && <div className="text-xs text-amber-700">{p.breed.assessment.displayLabel}</div>}
        </div>
      )}

      {/* ---------- Suggestions ---------- */}
      <div className="mt-8">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-700">How we can help {animal.name}</h3>
        <div className="mt-3 flex flex-col">
          {visibleSuggestions.length > 0 ? (
            visibleSuggestions.map((s) => (
              <SuggestionCard
                key={s.id}
                suggestion={s}
                onToggle={() => handleSuggestionChange(s, s.status === "done" ? "open" : "done")}
                onDismiss={() => handleSuggestionChange(s, "dismissed")}
              />
            ))
          ) : (
            <p className="text-sm text-slate-500">No suggestions right now.</p>
          )}
        </div>
        {!exited && <form
          className="mt-2 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const msg = newSuggestion.trim();
            if (!msg) return;
            run(async () => {
              await addSuggestion(animal.id, msg);
              setNewSuggestion("");
              reload();
              onChanged();
            });
          }}
        >
          <input
            value={newSuggestion}
            onChange={(e) => setNewSuggestion(e.target.value)}
            placeholder="Add suggestion…"
            aria-label="Add suggestion"
            maxLength={300}
            className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm outline-none focus:border-teal-500"
          />
          <button type="submit" disabled={busy || !newSuggestion.trim()} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-40">
            <Plus className="size-4" /> Add
          </button>
        </form>}
      </div>

      {error && (
        <p role="alert" className="mt-3 text-sm text-red-600">
          {error}
        </p>
      )}

      {/* ---------- Action history ---------- */}
      <div className="mt-8">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">Recent action history</h3>
        <div className="mt-3 flex flex-col gap-3">
          {animal.actionHistory.length > 0 ? (
            [...animal.actionHistory].reverse().map((log) => (
              <div key={log.id} className="flex gap-2 text-sm">
                <History className="mt-0.5 size-4 shrink-0 text-slate-400" />
                <div>
                  <div className="text-slate-700">
                    {log.description} by <span className="font-semibold">{log.staff}</span>
                  </div>
                  <div className="text-xs text-slate-400">{formatShortDate(log.date)}</div>
                </div>
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500">No actions yet.</p>
          )}
        </div>
        <p className="mt-6 text-xs text-slate-400">Staff actions and dismissals are logged to help improve future model suggestions.</p>
      </div>

    </div>
  );
}

function SectionTitle({ children }: { children: ReactNode }) {
  return <div className="text-sm font-semibold uppercase tracking-wide text-slate-700">{children}</div>;
}

function SuggestionCard({ suggestion, onToggle, onDismiss }: { suggestion: Suggestion; onToggle: () => void; onDismiss: () => void }) {
  const done = suggestion.status === "done";
  const [leaving, setLeaving] = useState(false);

  function handleDismissClick() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      onDismiss();
      return;
    }
    setLeaving(true);
  }

  return (
    <div
      className={"grid transition-all duration-300 ease-in-out " + (leaving ? "grid-rows-[0fr] translate-x-8 opacity-0" : "grid-rows-[1fr]")}
      onTransitionEnd={(e) => {
        if (leaving && e.target === e.currentTarget && e.propertyName === "grid-template-rows") onDismiss();
      }}
    >
      <div className="min-h-0 overflow-hidden pb-3">
        <div className={"rounded-xl border p-4 transition-colors " + (done ? "border-teal-200 bg-teal-50/50" : "border-slate-200")}>
          <div className="flex items-start justify-between gap-2">
            <p className={"text-sm " + (done ? "text-slate-400 line-through" : "text-slate-900")}>{suggestion.message}</p>
          </div>
          <div className="mt-3 flex items-center justify-between">
            <label className="flex cursor-pointer items-center gap-2 text-sm font-semibold text-teal-700">
              <input type="checkbox" checked={done} onChange={onToggle} disabled={leaving} className="size-4 accent-teal-600" />
              {suggestion.actionLabel ?? "Done"}
            </label>
            {!done && (
              <button onClick={handleDismissClick} disabled={leaving} className="text-xs text-slate-400 underline underline-offset-2 hover:text-slate-600">
                Dismiss
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
