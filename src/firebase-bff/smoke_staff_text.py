"""Explicit operator check: one synthetic request, no animal records or writes."""
import argparse
import os

from llm_text import draft_description


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="require a real Vertex response; uses configured project quota")
    args = parser.parse_args()
    if not args.live:
        os.environ["FURCAST_LLM_ENABLED"] = "false"
    elif os.getenv("FURCAST_LLM_ENABLED", "").lower() not in {"1", "true", "yes"}:
        parser.error("Enable the Vertex provider on the BFF before running --live.")
    result = draft_description({"name": "Buddy"}, {"species": "Dog", "breedAtIntake": "Boxer"}, "Adult")
    print(f"{result['source']}: {result['description']}")
    good = ("Buddy" in result["description"] and "Boxer" in result["description"]
            and result["source"] == ("llm" if args.live else "template"))
    if not good:
        raise SystemExit("Smoke check did not observe the expected source and facts. See the BFF logs.")


if __name__ == "__main__":
    main()
