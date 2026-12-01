// src/pages/EditIntakePage.tsx — /animals/:animalId/edit
// Edit an existing animal with the same 5-step page as New Intake, prefilled from GET /animals/{id}.

import { Link, useParams } from "react-router";
import { LoaderCircle } from "lucide-react";
import { ApiError, getAnimal } from "@/services/api";
import { useApiQuery } from "@/hooks/useApiQuery";
import { animalToDraft } from "@/lib/editAnimal";
import { createStateFromDraft } from "@/lib/intakeReducer";
import IntakeEditor from "@/components/intake/IntakeEditor";

export default function EditIntakePage() {
  const { animalId = "" } = useParams();
  const q = useApiQuery(() => getAnimal(animalId), animalId);

  if (q.error) {
    const notFound = q.error instanceof ApiError && q.error.status === 404;
    return (
      <main className="flex flex-1 flex-col items-center justify-center gap-3 bg-slate-50">
        <p role="alert" className="text-slate-700">
          {notFound ? "Animal not found." : `Could not load this animal: ${q.error.message}`}
        </p>
        <Link to="/dashboard" className="text-sm font-medium text-teal-700 underline underline-offset-2">
          Back to Dashboard
        </Link>
      </main>
    );
  }
  if (!q.data) {
    return (
      <main className="flex flex-1 items-center justify-center bg-slate-50 text-sm text-slate-500">
        <LoaderCircle className="mr-2 size-4 animate-spin" /> Loading…
      </main>
    );
  }
  // key: start from a fresh draft for each animal
  return <IntakeEditor key={q.data.id} mode="edit" animal={q.data} initialState={createStateFromDraft(animalToDraft(q.data))} />;
}
