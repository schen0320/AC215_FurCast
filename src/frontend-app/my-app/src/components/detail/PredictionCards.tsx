// src/components/detail/PredictionCards.tsx
// The four model result cards on the animal detail page.

import type { Animal, BreedPrediction, PhotoScorePrediction } from "@/api/types";
import ModelCard from "@/components/predictions/ModelCard";
import PredictionValue from "@/components/predictions/PredictionValue";
import {
  displayAdoption,
  displayPhotoScore,
  displayRemaining,
  formatBreedName,
  formatPercent,
  reasonText,
  statusDisplay,
} from "@/lib/predictionDisplay";

export default function PredictionCards({ animal }: { animal: Animal }) {
  const p = animal.predictions;
  const d = animal.days_in_shelter;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <ModelCard modelKey="adoption_30d" computedAt={p.adoption_30d.computed_at}>
        <PredictionValue size="lg" display={displayAdoption(p.adoption_30d, d)} />
        {p.adoption_30d.p_adopt_next30 !== null && (
          <p className="mt-2 text-xs text-slate-500">
            Probability of adoption between day {p.adoption_30d.days_in_shelter} and day{" "}
            {(p.adoption_30d.days_in_shelter ?? 0) + (p.adoption_30d.horizon_days ?? 30)}, if still in care on day{" "}
            {p.adoption_30d.days_in_shelter}.
          </p>
        )}
      </ModelCard>

      <ModelCard modelKey="remaining_stay" computedAt={p.remaining_stay.computed_at}>
        <PredictionValue size="lg" display={displayRemaining(p.remaining_stay, d)} />
        {p.remaining_stay.exceeds_prediction_window && (
          <p className="mt-2 text-xs text-slate-500">
            The median is beyond the model's 90-day curve, so only a lower bound is known.
          </p>
        )}
        {p.remaining_stay.estimated_days !== null && (
          <p className="mt-2 text-xs text-slate-500">
            Median additional days until any exit, counted from day {p.remaining_stay.days_in_shelter}.
          </p>
        )}
      </ModelCard>

      <ModelCard modelKey="photo_score" computedAt={p.photo_score.computed_at}>
        <PhotoScoreBody score={p.photo_score} />
      </ModelCard>

      <ModelCard modelKey="breed" computedAt={p.breed.computed_at}>
        <BreedBody breed={p.breed} />
      </ModelCard>
    </div>
  );
}

function PhotoScoreBody({ score }: { score: PhotoScorePrediction }) {
  return (
    <>
      <PredictionValue size="lg" display={displayPhotoScore(score)} />
      {score.meaning && <p className="mt-2 text-xs text-slate-500">Model note: “{score.meaning}”</p>}
      <p className="mt-1 text-xs text-slate-500">Score for the cover photo. Population: PetFinder.my (Malaysia).</p>
    </>
  );
}

export function BreedBody({ breed }: { breed: BreedPrediction }) {
  if (!breed.predictions || breed.predictions.length === 0) {
    return <PredictionValue size="lg" display={statusDisplay(breed.status, breed.reason)} />;
  }
  const a = breed.assessment;
  return (
    <div>
      {breed.status !== "ok" && (
        <p className="mb-2 text-xs text-amber-700">
          Last result shown — {reasonText(breed.reason) ?? breed.status.replace(/_/g, " ")}
        </p>
      )}
      {a?.is_uncertain && (
        <p className="mb-2 rounded-md bg-amber-50 px-3 py-2 text-sm font-medium text-amber-800">
          {a.display_label ?? "Uncertain"}
          {a.requires_human_review && " — staff review recommended"}
        </p>
      )}
      <ol className="space-y-1.5">
        {breed.predictions.map((c, i) => (
          <li key={c.breed} className="flex items-baseline justify-between gap-3 text-sm">
            <span className={i === 0 ? "font-semibold text-slate-900" : "text-slate-700"}>
              {i + 1}. {formatBreedName(c.breed)}
            </span>
            <span className="tabular-nums text-slate-500">{formatPercent(c.probability)}</span>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-xs text-slate-500">
        Classifier scores (uncalibrated), not proof of ancestry.
        {a && a.reason_codes.length > 0 && (
          <> Flagged because: {a.reason_codes.map((r) => r.replace(/_/g, " ")).join(", ")} (policy {a.policy.version}).</>
        )}
      </p>
    </div>
  );
}
