// src/lib/sourceLabels.ts — labels used by SourceBadge and the badge legend
import type { Population, SourceType } from "@/types/api";

export const SOURCE_LABELS: Record<SourceType, string> = {
  model: "Model output",
  rule: "Rule (deterministic calculation)",
  staff: "Entered or edited by staff",
  template: "Template text",
  llm: "AI-assisted text",
};

export const POPULATION_LABELS: Record<Population, string> = {
  austin_animal_center: "Austin Animal Center (Texas, US)",
  petfinder_my: "PetFinder.my (Malaysia)",
  oxford_iiit_pet: "Oxford-IIIT Pet (37 breeds)",
};

export const SOURCE_LEGEND: Record<SourceType, string> = {
  model: "Output of a real model (Austin lgbm / cox_cs, Pawpularity, breed). The popover shows the model, version, when it was computed and the population it was trained on.",
  rule: "A fixed rule or calculation, e.g. species from the breed class, age in days, the cover suggestion. Rules live in src/config/rules.ts.",
  staff: "Entered or changed by shelter staff.",
  template: "Text filled in from a template (not AI).",
  llm: "Text drafted with a language model from the facts provided.",
};
