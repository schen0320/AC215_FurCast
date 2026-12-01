// src/lib/modelFeedback.ts
// “All edits are logged to help evaluate and improve the models”
// AI/rule original values vs the staff's final values, for: cover photo, species, breed, isMixed
// (ageGroup / coatColor are no longer AI estimates). Sent with publish; the BFF stores each edit
// as a feedback event (contract §4.5, §5.5).

import type { FieldEdit, IntakeSubmission } from "@/types/api";
import type { IntakeDraft } from "@/types/intake";
import { draftToPredictionInput } from "@/lib/intake";
import { modelBreed } from "@/lib/rules";

export function buildEditLog(draft: IntakeDraft): FieldEdit[] {
  const edits: FieldEdit[] = [];
  const name = (id: string | null) => draft.photos.find((p) => p.id === id)?.fileName ?? null;

  if (draft.aiSuggestedCoverId && draft.coverPhotoId !== draft.aiSuggestedCoverId) {
    edits.push({ field: "coverPhoto", model: "photo_score", aiValue: name(draft.aiSuggestedCoverId), finalValue: name(draft.coverPhotoId) });
  }

  const e = draft.estimate;
  const a = draft.attributes;
  if (e && a) {
    const aiSpecies = e.speciesFromBreed.value;
    if (aiSpecies && aiSpecies !== a.species) {
      edits.push({ field: "species", model: "breed_identification", aiValue: aiSpecies, finalValue: a.species });
    }
    // breed: compared with the prefilled model breed
    const aiBreed = modelBreed(e);
    const finalBreed = a.breedAtIntake.trim() || null;
    if (aiBreed && aiBreed !== finalBreed) {
      edits.push({ field: "breed", model: "breed_identification", aiValue: aiBreed, finalValue: finalBreed });
    }
    const aiMixed = e.breedModel.assessment?.isUncertain;
    if (aiMixed !== undefined && aiMixed !== a.isMixed) {
      edits.push({ field: "isMixed", model: "breed_identification", aiValue: String(aiMixed), finalValue: String(a.isMixed) });
    }
  }
  return edits;
}

// Request body for POST /api/v1/intakes/{id}/publish
export function buildIntakeSubmission(draft: IntakeDraft): IntakeSubmission {
  if (!draft.intakeId) throw new Error("This draft has no server intake yet.");
  const e = draft.estimate;
  const p = draft.profile;
  const descriptionSource =
    draft.templateDescription !== null && draft.description.trim() === draft.templateDescription.trim() ? "template" : "staff";
  return {
    intakeId: draft.intakeId,
    submittedAt: new Date().toISOString(),
    ai: {
      suggestedCoverId: draft.aiSuggestedCoverId,
      breedModelPhotoId: e?.breedModel.photoId ?? null,
      speciesFromBreed: e?.speciesFromBreed.value === "Dog" || e?.speciesFromBreed.value === "Cat" ? e.speciesFromBreed.value : null,
      austinBreedSuggestion: e?.austinBreedSuggestion?.value ?? null,
      // The top-1 breed is always prefilled now; true when it was an Austin category
      austinBreedPrefilled: !!e?.austinBreedSuggestion,
      isUncertain: e?.breedModel.assessment?.isUncertain ?? null,
    },
    final: {
      coverPhotoId: draft.coverPhotoId,
      intakeDate: p.intakeDate,
      predictionInput: draftToPredictionInput(draft),
      isMixed: draft.attributes?.isMixed ?? false,
      ageGroup: draft.attributes?.ageGroupSource === "staff" && draft.attributes.ageGroup ? draft.attributes.ageGroup : null,
      profile: {
        name: p.name.trim(),
        spayedNeutered: p.spayedNeutered,
        vaccination: p.vaccination,
        goodWithKids: p.goodWithKids,
        goodWithDogs: p.goodWithDogs,
        goodWithCats: p.goodWithCats,
        specialNeeds: p.specialNeeds,
        behaviorNotes: p.behaviorNotes,
      },
      description: draft.description,
      descriptionSource,
    },
    edits: buildEditLog(draft),
  };
}
