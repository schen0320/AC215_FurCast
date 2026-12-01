// Draft text has one provenance anchor. Manual edits never carry the original AI proof.
import type { IntakeAttributes, IntakeDraft, ProfileDetails } from "@/types/intake";
import type { AgeGroup } from "@/types/api";

export type DraftGenerator = "llm" | "template";
export interface GeneratedDescription {
  description: string;
  source: DraftGenerator;
  descriptionProof?: string;
}

type Anchor = Pick<IntakeDraft, "templateDescription" | "generatedDescriptionSource" | "description" | "descriptionProof">;

export function descriptionOrigin(d: Anchor): DraftGenerator | "staff" {
  if (typeof d.templateDescription !== "string" || d.description !== d.templateDescription) return "staff";
  // Pre-LLM drafts used only the fixed template.
  return d.generatedDescriptionSource ?? "template";
}

export function publicationOrigin(d: Anchor) {
  const descriptionSource = descriptionOrigin(d);
  return {
    descriptionSource,
    ...(descriptionSource === "llm" && d.descriptionProof ? { descriptionProof: d.descriptionProof } : {}),
  };
}

export function descriptionSnapshot(d: IntakeDraft) {
  return { id: d.id, profile: d.profile, attributes: d.attributes, description: d.description };
}

export type DescriptionSnapshot = ReturnType<typeof descriptionSnapshot>;
export function stillMatches(d: IntakeDraft, prev: DescriptionSnapshot) {
  return d.id === prev.id && d.profile === prev.profile && d.attributes === prev.attributes && d.description === prev.description;
}

export interface BioInput {
  profile: ProfileDetails;
  attributes: IntakeAttributes | null;
  ageGroup: AgeGroup | null;
}

// Staff-entered profile facts for the draft (the BFF passes them to Gemini when enabled).
// No intake dates or type, shelter information, images, model scores or private identifiers.
export function bioFacts({ profile: p, attributes: a, ageGroup }: BioInput) {
  return {
    profile: {
      name: p.name.trim(), sexAtIntake: p.sexAtIntake, spayedNeutered: p.spayedNeutered, vaccination: p.vaccination,
      goodWithKids: p.goodWithKids, goodWithDogs: p.goodWithDogs, goodWithCats: p.goodWithCats,
      specialNeeds: p.specialNeeds.trim(), behaviorNotes: p.behaviorNotes.trim(),
    },
    attributes: a ? {
      species: a.species, breedAtIntake: a.breedAtIntake.trim(),
      isMixed: a.isMixed, colorAtIntake: a.colorAtIntake.trim(),
    } : null,
    ageGroup,
  };
}

export function templateBio(input: BioInput): GeneratedDescription {
  const {profile, attributes: a, ageGroup} = bioFacts(input);
  const name = profile.name || "this pet";
  const kind = a?.breedAtIntake ? a.breedAtIntake + (a.isMixed ? " mix" : "") : a?.species?.toLowerCase();
  const description = [`Meet ${name}!`];
  if (kind) {
    const group = ageGroup && !["Puppy", "Kitten"].includes(ageGroup) ? ageGroup.toLowerCase() + " " : "";
    description.push(`${name} is ${/^[aeiou]/i.test(group + kind) ? "an" : "a"} ${group}${kind}.`);
  }
  if (a?.colorAtIntake && a.colorAtIntake.toLowerCase() !== "unknown") description.push(`Coat color: ${a.colorAtIntake}.`);
  const good = [profile.goodWithKids === "yes" && "children", profile.goodWithDogs === "yes" && "dogs", profile.goodWithCats === "yes" && "cats"].filter(Boolean);
  if (good.length) description.push(`Staff marked ${name} as good with ${good.join(" and ")}.`);
  return { description: description.join(" "), source: "template" };
}

export function isGeneratedDescription(x: unknown): x is GeneratedDescription {
  if (!x || typeof x !== "object") return false;
  const r = x as Partial<GeneratedDescription>;
  return typeof r.description === "string" && Boolean(r.description.trim()) &&
    (r.source === "template" || (r.source === "llm" && typeof r.descriptionProof === "string" && Boolean(r.descriptionProof)));
}
