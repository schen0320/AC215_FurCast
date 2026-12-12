"""Export offline review results using the test-owned final-text oracle.

Run from src/firebase-bff: .venv/bin/python tests/replay_vaccination_review.py
No ADC, real provider call, database or deployed service is used.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import llm_text
from test_llm_vaccination_matrix import (
    ENV, EXPECTED_BODY, FIXTURE, FIXTURE_SHA256, STATUSES, expected_text,
    profile_for, provider_response,
)


def replay():
    raw = FIXTURE.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != FIXTURE_SHA256:
        raise ValueError("Review fixture SHA-256 mismatch")
    fixture = json.loads(raw)
    if len(fixture["cases"]) != 38:
        raise ValueError("Review fixture must contain 38 cases")
    records = []
    for case in fixture["cases"]:
        for status in STATUSES:
            profile = profile_for(status, **case["profile"])
            with patch.dict(os.environ, ENV, clear=True), patch.object(
                llm_text, "_provider_result", return_value=provider_response(case["mock_draft"])
            ) as provider:
                actual = llm_text.draft_description(profile, case["attributes"])
            provider.assert_called_once()
            expected = {"description": expected_text(EXPECTED_BODY[case["id"]], status), "source": "llm"}
            records.append({"id": case["id"], "category": case["category"], "vaccination": status,
                            "actual": actual, "expected": expected, "final_display_match": actual == expected,
                            "legacy_expected_source": case["expected_source"][status],
                            "legacy_source_policy_difference": actual["source"] != case["expected_source"][status]})
    source = Path(llm_text.__file__)
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source.parent, text=True, capture_output=True, check=True)
    summary = {"code_commit": git.stdout.strip(), "llm_text_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
               "fixture_sha256": digest, "replays": len(records), "final_display_differences": sum(not r["final_display_match"] for r in records),
               "legacy_source_policy_differences": sum(r["legacy_source_policy_difference"] for r in records),
               "actual_sources": dict(collections.Counter(r["actual"]["source"] for r in records)),
               "category_counts": dict(collections.Counter(r["category"] for r in records)), "live_provider_calls": 0}
    return {"summary": summary, "records": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write all 190 results; does not overwrite an existing file")
    args = parser.parse_args()
    result = replay()
    if args.output:
        with args.output.open("x") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    print(json.dumps(result["summary"], indent=2))
    raise SystemExit(bool(result["summary"]["final_display_differences"]))
