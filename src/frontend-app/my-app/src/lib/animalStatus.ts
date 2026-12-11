// src/lib/animalStatus.ts
// Display labels for exit outcomes and adoption holds (PATCH /animals/{id} exitReason / hold)

import type { ExitReason, HoldReason } from "@/types/api";

export const EXIT_REASON_LABELS: Record<ExitReason, string> = {
  adopted: "Adopted",
  transferred: "Transferred",
  returned_to_owner: "Returned to owner",
  died: "Died",
  euthanized: "Euthanized",
  other: "Other",
};

export const HOLD_REASON_LABELS: Record<HoldReason, string> = {
  medical: "Medical",
  behavior: "Behavior",
  stray_hold: "Stray hold",
  foster: "Foster",
  other: "Other",
};
