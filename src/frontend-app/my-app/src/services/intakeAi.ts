// src/services/intakeAi.ts
// Intake service functions. Same names as the prototype; the insides now call the BFF
// (src/services/api.ts, contract §4) instead of returning fake values.
// Descriptions use the authenticated BFF in live mode and a labeled local template in mock mode.

import type { Animal, EstimateResponse, RatePhotosResponse, UploadedPhoto } from "@/types/api";
import { bioFacts, isGeneratedDescription, templateBio, type BioInput, type GeneratedDescription } from "@/lib/descriptionDraft";
import { USE_MOCK } from "@/config/env";
import { ApiError, request, createIntake, estimateIntake, publishIntake, rateIntakePhotos, uploadIntakePhotos } from "@/services/api";
import { buildIntakeSubmission } from "@/lib/modelFeedback";
import { estimateFromBreedModel } from "@/lib/rules";
import type { IntakeDraft } from "@/types/intake";

// ======================================================
// 0. Photo upload (creates the BFF draft first if needed)
//    POST /api/v1/intakes, POST /api/v1/intakes/{id}/photos
// ======================================================
export async function uploadPhotos(intakeId: string | null, files: File[]): Promise<{ intakeId: string; photos: UploadedPhoto[] }> {
  const id = intakeId ?? (await createIntake()).intakeId;
  const { photos } = await uploadIntakePhotos(id, files);
  return { intakeId: id, photos };
}

// ======================================================
// 1. Photo scores (Pawpularity, PetFinder.my population)
//    POST /api/v1/intakes/{id}/photos/rate
// ======================================================
export interface RatePhotosRequest {
  intakeId: string;
  photos: { id: string; fileName: string }[];
}

export function ratePhotos(req: RatePhotosRequest): Promise<RatePhotosResponse> {
  return rateIntakePhotos(req.intakeId, req.photos.map((p) => p.id));
}

// ======================================================
// 2. Breed model (cover photo) + species rule + Austin breed mapping
//    POST /api/v1/intakes/{id}/estimate
// ======================================================
export interface EstimateAttributesRequest {
  intakeId: string;
  coverPhotoId: string;
}

export async function estimateAttributes(req: EstimateAttributesRequest): Promise<EstimateResponse> {
  const result = await estimateIntake(req.intakeId, req.coverPhotoId);
  // Species and the Austin breed come from the rules, applied to the model's top-1 class
  return estimateFromBreedModel(result.breedModel);
}

// ======================================================
// 3. Draft a profile bio, without sending private staff notes or prediction scores.
export async function generateDescription(input: BioInput): Promise<GeneratedDescription> {
  if (USE_MOCK) return templateBio(input);
  try {
    const result = await request<unknown>("/intakes/description-draft", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(bioFacts(input)),
    });
    return isGeneratedDescription(result) ? result : templateBio(input);
  } catch (err) {
    // An unavailable provider normally falls back on the BFF. Also support disconnected
    // browsers or an older BFF; auth, access and validation errors must stay visible.
    if (err instanceof ApiError && (err.status === 0 || err.status === 404 || err.status >= 500)) return templateBio(input);
    throw err;
  }
}

// ======================================================
// 4. Publish: the BFF calls the Austin models and returns the animal with predictions
//    POST /api/v1/intakes/{id}/publish
// ======================================================
export function publish(draft: IntakeDraft, draftVersion?: number): Promise<Animal> {
  return publishIntake({ ...buildIntakeSubmission(draft), draftVersion });
}
