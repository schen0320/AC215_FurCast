// src/types/animal.ts
// Dashboard types now come from the BFF contract (src/types/api.ts, docs/ms4/openapi.yaml v0.3).
// Removed from the prototype: PriorityTier, estimatedRemainingDays, photoFeedback.
export type {
  ActionLog,
  AgeGroup,
  Animal,
  AnimalSummary,
  DashboardSummary,
  Species,
  Suggestion,
  SuggestionStatus,
} from "@/types/api";
