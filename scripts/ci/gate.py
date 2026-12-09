"""Only planned skips are acceptable; required jobs must succeed."""

import json
import os
from pathlib import Path

from impact import JOBS


def failures(expected, results):
    errors = []
    if set(expected) != set(JOBS) or any(type(flag) is not bool for flag in expected.values()):
        return ["invalid or incomplete selection plan"]
    for name in ("changes", "policy", *JOBS):
        status = results.get(name, {}).get("result", "missing")
        required = name in {"changes", "policy"} or expected.get(name, False)
        allowed = {"success"} if required else {"success", "skipped"}
        if status not in allowed:
            errors.append(f"{name}: {status} (required={required})")
    return errors


def main():
    expected = json.loads(os.environ["EXPECTED_JSON"])
    results = json.loads(os.environ["NEEDS_JSON"])
    errors = failures(expected, results)
    lines = ["## M5 CI Gate", "", "| Job | Planned | Result |", "| --- | --- | --- |"]
    for name, item in results.items():
        lines.append(f"| {name} | {expected.get(name, True)} | {item['result']} |")
    lines.extend(
        [
            "",
            "Full includes the isolated Compose application suite, not production cloud/model acceptance.",
            "React browser tests use MSW. Backend TCP tests use fixture workers.",
            "Application E2E uses the production BFF with fixture identity, memory storage and model workers.",
        ]
    )
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a") as stream:
            stream.write("\n".join(lines) + "\n")
    if errors:
        raise SystemExit("CI failed: " + "; ".join(errors))
    print("PASS: every selected job succeeded; only planned skips accepted")


if __name__ == "__main__":
    main()
