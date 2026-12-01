// src/lib/editAnimal.ts
// Editing an existing animal reuses the New Intake page:
//   animalToDraft()      — turn GET /animals/{id} into an IntakeDraft (all steps completed)
//   draftToAnimalUpdate() — diff the edited draft against the animal → PATCH /animals/{id} body

import type { Animal, AnimalUpdate, EstimateResponse, PredictionInput } from "@/types/api";
import type { IntakeDraft } from "@/types/intake";
import { createEmptyDraft, draftAgeDays } from "@/lib/intake";
import { bestPhotoId } from "@/lib/intakeReducer";
import { ageValueFromDays, austinBreedFor, speciesFromOxfordClass } from "@/lib/rules";
import { AUSTIN_BREED_RULE_ID, OXFORD_SPECIES_RULE_ID } from "@/config/rules";

// The stored breed result, with the species / Austin-breed rules applied as in /estimate
function estimateFromAnimal(a: Animal): EstimateResponse | null {
  const breed = a.predictions.breed;
  if (!breed.predictions?.length) return null;
  const top = breed.predictions[0].breed;
  const mapped = austinBreedFor(top, breed.assessment);
  return {
    breedModel: breed,
    speciesFromBreed: {
      value: speciesFromOxfordClass(top),
      sourceInfo: { source: "rule", ruleId: OXFORD_SPECIES_RULE_ID, basedOn: "breedModel.predictions[0].breed" },
    },
    austinBreedSuggestion: mapped
      ? { ...mapped, sourceInfo: { source: "rule", ruleId: AUSTIN_BREED_RULE_ID, basedOn: "breedModel.predictions[0].breed" } }
      : null,
  };
}

export function animalToDraft(a: Animal): IntakeDraft {
  const pi = a.predictionInput;
  const age = ageValueFromDays(pi.ageDaysApprox);
  const photos = a.photos.map((ph) => ({ id: ph.photoId, fileName: ph.photoId, previewUrl: ph.url, rating: ph.photoScore }));
  return {
    ...createEmptyDraft(),
    id: `edit-${a.id}`,
    editingAnimalId: a.id,
    photos,
    coverPhotoId: a.coverPhotoId,
    aiSuggestedCoverId: bestPhotoId(photos),
    estimate: estimateFromAnimal(a),
    attributes: {
      species: pi.species,
      speciesSource: "staff",
      breedAtIntake: pi.breedAtIntake ?? "",
      breedSource: pi.breedAtIntake ? "staff" : null,
      isMixed: a.isMixed,
      ageValue: age.value,
      ageUnit: age.unit,
      ageGroup: a.ageGroupSource === "staff" && a.ageGroup ? a.ageGroup : "",
      ageGroupSource: a.ageGroupSource === "staff" && a.ageGroup ? "staff" : null,
      colorAtIntake: pi.colorAtIntake ?? "",
    },
    profile: {
      name: a.name,
      sexAtIntake: pi.sexAtIntake ?? "",
      intakeDate: a.intakeDate,
      intakeType: pi.intakeType ?? "",
      intakeCondition: pi.intakeCondition ?? "",
      spayedNeutered: a.profile.spayedNeutered ?? null,
      vaccination: a.profile.vaccination ?? "unknown",
      goodWithKids: a.profile.goodWithKids ?? "unknown",
      goodWithDogs: a.profile.goodWithDogs ?? "unknown",
      goodWithCats: a.profile.goodWithCats ?? "unknown",
      specialNeeds: a.profile.specialNeeds ?? "",
      behaviorNotes: a.profile.behaviorNotes ?? "",
    },
    templateDescription: null,
    description: a.description.text,
    completedStep: 4, // every step is already done; Review (step 5) is open
  };
}

const orNull = (s: string) => (s.trim() === "" ? null : s.trim());

// Only the fields that differ from the loaded animal. `initial` is the draft built by
// animalToDraft, used to detect whether the (rounded) age inputs were changed.
export function draftToAnimalUpdate(a: Animal, initial: IntakeDraft, d: IntakeDraft): AnimalUpdate {
  const body: AnimalUpdate = {};
  const p = d.profile;
  const attrs = d.attributes;
  if (p.name.trim() !== a.name) body.name = p.name.trim();
  if (p.intakeDate !== a.intakeDate) body.intakeDate = p.intakeDate;

  const pi: Partial<PredictionInput> = {};
  if (attrs?.species && attrs.species !== a.predictionInput.species) pi.species = attrs.species;
  const sex = p.sexAtIntake === "" ? null : p.sexAtIntake;
  if (sex !== a.predictionInput.sexAtIntake) pi.sexAtIntake = sex;
  if (orNull(p.intakeType) !== a.predictionInput.intakeType) pi.intakeType = orNull(p.intakeType);
  if (orNull(p.intakeCondition) !== a.predictionInput.intakeCondition) pi.intakeCondition = orNull(p.intakeCondition);
  if (attrs && orNull(attrs.breedAtIntake) !== a.predictionInput.breedAtIntake) pi.breedAtIntake = orNull(attrs.breedAtIntake);
  if (attrs && orNull(attrs.colorAtIntake) !== a.predictionInput.colorAtIntake) pi.colorAtIntake = orNull(attrs.colorAtIntake);
  if (attrs && initial.attributes && (attrs.ageValue !== initial.attributes.ageValue || attrs.ageUnit !== initial.attributes.ageUnit)) {
    pi.ageDaysApprox = draftAgeDays(d);
  }
  if (Object.keys(pi).length) body.predictionInput = pi;
  if (attrs && attrs.isMixed !== a.isMixed) body.isMixed = attrs.isMixed;
  // Age group: send only a staff choice that differs from what is stored (null = derive from age)
  const staffGroup = attrs?.ageGroupSource === "staff" && attrs.ageGroup ? attrs.ageGroup : null;
  const storedStaffGroup = a.ageGroupSource === "staff" ? a.ageGroup : null;
  if (staffGroup !== storedStaffGroup) body.ageGroup = staffGroup;

  const profile: NonNullable<AnimalUpdate["profile"]> = {};
  const ip = initial.profile;
  if (p.spayedNeutered !== ip.spayedNeutered) profile.spayedNeutered = p.spayedNeutered;
  if (p.vaccination !== ip.vaccination) profile.vaccination = p.vaccination;
  if (p.goodWithKids !== ip.goodWithKids) profile.goodWithKids = p.goodWithKids;
  if (p.goodWithDogs !== ip.goodWithDogs) profile.goodWithDogs = p.goodWithDogs;
  if (p.goodWithCats !== ip.goodWithCats) profile.goodWithCats = p.goodWithCats;
  if (p.specialNeeds !== ip.specialNeeds) profile.specialNeeds = p.specialNeeds;
  if (p.behaviorNotes !== ip.behaviorNotes) profile.behaviorNotes = p.behaviorNotes;
  if (Object.keys(profile).length) body.profile = profile;

  if (d.description !== a.description.text) body.description = { text: d.description };
  if (d.coverPhotoId && d.coverPhotoId !== a.coverPhotoId) body.coverPhotoId = d.coverPhotoId;
  return body;
}
