"""Explicit operator check: two synthetic requests, no animal records or writes."""
import argparse
import os

from llm_text import draft_description, explain_predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="require two real Vertex responses; uses configured project quota")
    args = parser.parse_args()
    if not args.live:
        os.environ["FURCAST_LLM_ENABLED"] = "false"
    elif os.getenv("FURCAST_LLM_ENABLED", "").lower() not in {"1", "true", "yes"}:
        parser.error("Enable the Vertex provider on the BFF before running --live.")
    results = [
        draft_description({"name": "Buddy"}, {"species": "Dog", "breedAtIntake": "Boxer"}, "Adult"),
        explain_predictions({
            "status": "in_care", "daysInShelter": 14, "predictions": {
                "adoption30d": {"status": "ok", "daysInShelter": 14, "horizonDays": 30, "pAdoptNext30": .26},
                "remainingStay": {"status": "ok", "daysInShelter": 14, "endpoint": "any_exit",
                                  "statistic": "median", "exceedsPredictionWindow": False,
                                  "estimatedDays": 47, "lowerBoundDays": None}}}),
    ]
    for result in results:
        print(f"{result['source']}: {result.get('description') or result['explanation']}")
    good = ("Buddy" in results[0]["description"] and "Boxer" in results[0]["description"]
            and "26%" in results[1]["explanation"] and "47 days" in results[1]["explanation"]
            and all(v["source"] == ("llm" if args.live else "template") for v in results))
    if not good:
        raise SystemExit("Smoke check did not observe both expected sources and facts. See the BFF logs.")


if __name__ == "__main__":
    main()
