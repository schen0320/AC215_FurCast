"""Rule-generated suggestions (API contract §5.2 and Appendix C).

Each rule has a yes/no condition with no numeric threshold. `evaluate` keeps an animal's
rule suggestions in sync with its record:

- condition holds, no open suggestion for the rule, rule not snoozed -> add one;
- condition no longer holds -> close the open one (`done`, resolvedBy "system") and
  lift the snooze.

Staff marking a rule suggestion done or dismissed snoozes that rule until its
condition clears, so the same suggestion does not reappear on the next save.
Suggestion IDs are derived from the record, so a read that evaluates the rules
without saving yields the same IDs as the next write.
"""
from __future__ import annotations

RULES = {
    "no_photo_v1": ("Add a photo so adopters can see {name}.", "Add photo"),
    "cover_not_highest_v1": ("Another photo scored higher than the current cover.", "Change cover"),
    "no_description_v1": ("Add a description to {name}'s profile.", "Add description"),
    "confirm_breed_v1": ("The breed model flagged this breed as uncertain. Please confirm {name}'s breed.",
                         "Confirm breed"),
    "missing_model_inputs_v1": ("Some intake details are unknown ({fields}); adding them can make predictions "
                                "more specific.", "Complete intake details"),
}

# Model inputs and their display labels; only null and "__MISSING__" count as missing
# ("Unknown" sex is a real category in the training data).
MODEL_INPUT_LABELS = {
    "ageDaysApprox": "age", "intakeType": "intake type", "intakeCondition": "intake condition",
    "sexAtIntake": "sex", "breedAtIntake": "breed", "colorAtIntake": "color",
}

# Bookkeeping kept on the stored record but never returned by the API
INTERNAL_FIELDS = ("breedConfirmed", "ruleSnoozed", "completionLogs")


def missing_model_inputs(values: dict) -> list[str]:
    return [label for key, label in MODEL_INPUT_LABELS.items() if values.get(key) in (None, "__MISSING__")]


def _cover_not_highest(animal: dict) -> bool:
    scored = [p for p in animal["photos"] if (p.get("photoScore") or {}).get("status") == "ok"]
    if len(scored) < 2:
        return False
    best = max(scored, key=lambda p: p["photoScore"]["displayScore"])  # ties: earliest photo
    return best["photoId"] != animal["coverPhotoId"]


def condition(animal: dict, rule_id: str) -> list[str] | bool:
    """True (or the missing field labels) when the rule applies."""
    if rule_id == "no_photo_v1":
        return not animal["photos"]
    if rule_id == "cover_not_highest_v1":
        return _cover_not_highest(animal)
    if rule_id == "no_description_v1":
        return not (animal.get("description") or {}).get("text", "").strip()
    if rule_id == "confirm_breed_v1":
        assessment = (animal["predictions"].get("breed") or {}).get("assessment") or {}
        return bool(assessment.get("requiresHumanReview")) and not animal.get("breedConfirmed")
    if rule_id == "missing_model_inputs_v1":
        return missing_model_inputs(animal["predictionInput"])
    raise KeyError(rule_id)


def evaluate(animal: dict, stamp: str) -> None:
    """Add or system-close rule suggestions in place. `stamp` becomes createdAt of new ones."""
    suggestions = animal.setdefault("suggestions", [])
    if animal.get("status") == "exited" or animal.get("hold"):
        return  # closed record, or not open for adoption: no new promotion suggestions
    snoozed = set(animal.get("ruleSnoozed") or [])
    for rule_id, (message, action) in RULES.items():
        holds = condition(animal, rule_id)
        mine = [s for s in suggestions if s["sourceInfo"].get("ruleId") == rule_id]
        open_ = [s for s in mine if s["status"] == "open"]
        if holds:
            if not open_ and rule_id not in snoozed:
                fields = ", ".join(holds) if isinstance(holds, list) else ""
                suggestions.append({
                    "id": f"rule-{rule_id}-{len(mine) + 1}",
                    "message": message.format(name=animal["name"], fields=fields), "actionLabel": action,
                    "status": "open", "resolvedBy": None,
                    "sourceInfo": {"source": "rule", "ruleId": rule_id}, "createdAt": stamp,
                })
        else:
            for item in open_:
                item.update(status="done", resolvedBy="system")
            snoozed.discard(rule_id)
    animal["ruleSnoozed"] = sorted(snoozed)


def public(animal: dict) -> dict:
    for name in INTERNAL_FIELDS:
        animal.pop(name, None)
    return animal
