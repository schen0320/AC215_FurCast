# Vaccination generation review

The BFF now owns the optional vaccination status sentence. Gemini keeps writing adoption prose; its vaccination claims are removed before final display. This is a local change based on `4aeec49b0b5f02f6ea0549df20ea2896a68843a6`, not a deployment or live Gemini test.

## Replay evidence

The original fixture is preserved byte-for-byte at [tests/fixtures/FurCast-PR14-review-matrix.json](../../../../../src/firebase-bff/tests/fixtures/FurCast-PR14-review-matrix.json), SHA-256 `1b9b2bbf2238d391e25758a439f82eb61e969d53dae41ef2ed2518a374813765`. All 38 texts × five states were first replayed through the unchanged public `llm_text.draft_description` entry point on a clean `4aeec49` worktree, mocking only the Vertex response. Results match every observation embedded in the original fixture. The old contract disagreed in 43/190 pairs: 22 unsafe acceptances and 21 false rejections.

The fixture has six category labels: five problem groups plus combined-claim/authority cases. The table preserves those labels.

| Original category | Pairs | Baseline source-policy differences | New final-display differences |
|---|---:|---:|---:|
| attribution | 15 | 4 | 0 |
| meaning_and_time | 30 | 5 | 0 |
| multiple_claims_and_authority | 25 | 0 | 0 |
| ordinary_adoption_prose | 35 | 17 | 0 |
| specific_medical_detail | 40 | 7 | 0 |
| unknown_and_equivalents | 45 | 10 | 0 |
| Total | 190 | 43 | 0 |

The new oracle is a hand-authored expected paragraph for each of the 38 cases plus three fixed, test-owned status sentences. It does not ask the production guard whether its own output is safe. [All 190 before/after rows](matrix-results.csv) include the final text, sources and both policies; [machine-readable totals](summary.json) include the exact tested source-file hash.

## Display and provenance contract

- `fully`, `partial` and `none` supply exactly one server-rendered intake-record sentence. Unknown/missing supplies none; unknown is never rewritten as not vaccinated. Notes do not establish vaccination evidence.
- The model does not receive the structured vaccination value. Vaccine-related note sentences are also omitted from its input. Its output is still filtered, including aliases such as jabs/vaxxed, negation, future plans, places/providers and statements about other animals.
- Original nonmedical prose is retained. Mixed sentences recover only clear nonmedical clauses; medical continuations such as “received it yesterday,” including after an intervening normal sentence, are removed. Booster/K9, opportunity uses of shot and the recorded non-vaccine medication note remain usable.
- `source: llm` means actual generated prose remains in the AI-assisted composite. A surviving provider greeting counts, while the optional vaccination sentence is always server-generated. All 190 fixtures contain such a greeting, so all 190 now return llm; this **does not accept their raw medical claims**. If all model prose is removed, or transport/schema/contact/length checks fail, source is template.
- Consequently, 146 source values intentionally differ from the fixture's old whole-paragraph-rejection policy. These are enumerated in the CSV, not hidden failures. Final text and provenance have **zero remaining differences** against the independent new oracle.

The existing 25 Gemini test methods and their original inputs were retained (two names updated for the new behavior). Their final-text assertions now check removal and structured rendering instead of blanket fallback; the unchanged assertions were run and archived before adaptation. No tests were skipped or removed. Sixteen additional test methods cover the 190-pair matrix, medical anaphora, shape/provider errors, names, shot ambiguity, input immutability and the real BFF HTTP route. The HTTP test checks 200, final text, source and an independently calculated proof over the final repaired text, and verifies no profile save or scoring request occurs.

## Validation and remaining failures

| Check | Result | Exit code |
|---|---|---:|
| Original Gemini file, adapted display contract | 25/25 passed | 0 |
| Matrix and added boundary/API methods | 16/16 passed, including all 190 pairs | 0 |
| Full BFF suite | 62/63 passed | 1 |

The only full-suite failure is the unchanged baseline `test_gcs_bucket_can_use_separate_project`: expected `Client(project='photo-project')`, actual also includes `client_options={'quota_project_id': 'photo-project'}`. A fresh clean-baseline run reproduces the identical Expected/Actual lines. GCS code/tests remain untouched.

This is a bounded English vaccination guard, not a proof of arbitrary natural-language medical accuracy. The status remains whatever staff recorded at intake; it does not prove a vaccine, date, booster, follow-up plan or current immunity. Generation can conservatively discard ambiguous clauses. Staff review remains necessary.

## Reproduce

```bash
# Repository root, once if the existing locked environment is not installed
uv sync --locked --project src/firebase-bff
cd src/firebase-bff
.venv/bin/python -m unittest discover -s tests -p test_llm_text.py -v
.venv/bin/python -m unittest discover -s tests -p test_llm_vaccination_matrix.py -v
.venv/bin/python tests/replay_vaccination_review.py --output /tmp/furcast-pr14-review.json
.venv/bin/python -m unittest discover -s tests -v
```

The replay output path must not already exist. All provider calls are mocked; no ADC, Firebase or VM is needed. Preserve the expected nonzero full-suite exit while the baseline GCS assertion remains unresolved.

**Separate follow-up:** show a re-review prompt for an existing description after staff edits vaccination records. This change handles generation only. It does not change Keep my text, manual edits, publish controls, IAM or Compose. It has not been pushed, merged, deployed or accepted in the test-VM browser. Earlier Buddy-Test browser evidence belongs to `4aeec49`, not this change.
