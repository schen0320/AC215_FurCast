// src/services/intakeAi.ts
// Intake service functions. Same names as the prototype; the insides now call the BFF
// (src/services/api.ts, contract §4) instead of returning fake values.
// generateDescription stays in the frontend as a TEMPLATE (no text model exists; contract §4).

import type { Animal, EstimateResponse, RatePhotosResponse, UploadedPhoto } from "@/types/api";
import type { IntakeAttributes, ProfileDetails } from "@/types/intake";
import { createIntake, estimateIntake, publishIntake, rateIntakePhotos, uploadIntakePhotos } from "@/services/api";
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
// 3. Description draft: filled-in template (not AI), kept in the frontend
// ======================================================
export interface GenerateDescriptionRequest {
  profile: ProfileDetails;
  attributes: IntakeAttributes | null;
  ageGroup: string | null;
}

export interface GenerateDescriptionResponse {
  description: string;
}

// Rotate the opening sentence so Regenerate gives a different text each time
let generationCount = 0;
const OPENERS = ["Meet {name}!", "Say hello to {name}!", "{name} is ready for a new home!"];

export async function generateDescription(req: GenerateDescriptionRequest): Promise<GenerateDescriptionResponse> {
  const { profile: p, attributes: a } = req;
  const name = p.name.trim() || "This friend";
  const she = p.sexAtIntake === "Male" ? "He" : p.sexAtIntake === "Female" ? "She" : "They";
  const her = p.sexAtIntake === "Male" ? "his" : p.sexAtIntake === "Female" ? "her" : "their";
  const is = she === "They" ? "are" : "is";
  const has = she === "They" ? "have" : "has";
  const breed = a?.breedAtIntake.trim();
  const kind = [req.ageGroup?.toLowerCase(), breed ? `${breed}${a?.isMixed ? " mix" : ""}` : a?.species?.toLowerCase() ?? "pet"]
    .filter(Boolean)
    .join(" ");
  const article = /^[aeiou]/i.test(kind) ? "an" : "a";

  const sentences: string[] = [];
  sentences.push(OPENERS[generationCount % OPENERS.length].replace("{name}", name) + ` ${she} ${is} ${article} ${kind}.`);
  generationCount++;
  if (p.behaviorNotes.trim()) sentences.push(`Staff describe ${name} as: ${p.behaviorNotes.trim()}`);
  const goodWith: string[] = [];
  if (p.goodWithKids === "yes") goodWith.push("kids");
  if (p.goodWithDogs === "yes") goodWith.push("other dogs");
  if (p.goodWithCats === "yes") goodWith.push("cats");
  if (goodWith.length > 0) sentences.push(`${she} ${has} done wonderfully with ${goodWith.join(" and ")}.`);
  if (a?.colorAtIntake.trim()) {
    sentences.push(`${she} ${has} a beautiful ${a.colorAtIntake.trim().toLowerCase()} coat and can't wait to meet ${her} new family.`);
  }
  return { description: sentences.join(" ") };
}

// ======================================================
// 4. Publish: the BFF calls the Austin models and returns the animal with predictions
//    POST /api/v1/intakes/{id}/publish
// ======================================================
export function publish(draft: IntakeDraft, draftVersion?: number): Promise<Animal> {
  return publishIntake({ ...buildIntakeSubmission(draft), draftVersion });
}
