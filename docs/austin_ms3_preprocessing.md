# Austin MS3 preprocessing and review handoff

This version cleans and harmonizes the frozen legacy/current inputs and exports
reviewable competing-risk candidates. **Legacy has not been authorized to extend
train.** No reviewed old-to-new animal identity crosswalk was supplied or located
in the reviewed official descriptions. The default artifact therefore reports
`training_ready: false` and `delivery_status: blocked_legacy_identity`.

The active matrices retain the MS2 current train/validation/test episodes. Legacy
candidates and exclusion/provenance records are saved separately. This is a data
review handoff, not a completed legacy-augmented training release. No prediction
model was trained, scored, or deployed.

## Fixed versions and integration

- Frozen input/evaluation Git commit: `5b957962138e17f7b745d518da944a98d2f11055`.
- Integration target: `milestone3-runcloud`,
  `a19be4434ca5dfd8104922e13455427cb8e382b8`. The task initially used
  `milestone3-gcpsetup` at `cb4d49deb5482f65f7e221e4016199408a0fabec`, then
  fast-forwarded to the newly discovered three-commit cloud branch. No exact
  `milestone3` branch existed at the refreshed inventory. Existing GCP/W&B and
  Cloud Run files are preserved byte-for-byte; their deployment is not executed.
- The two old DVC pointers, old models, shared Compose, and MS2 branch are not
  changed. Inputs are verified against committed size and SHA-256 inventories
  in `src/data-processor/austin_los/configs/ms3_merged_v1.json` before and after
  processing.
- Austin remote: `gs://ac215-furcast/austin-los`. New review target:
  `results/austin_los/austin_merged_competing_v1_review.dvc`.
- Runtime results, exact hashes, timings, push/recovery results and test evidence
  are in [the evidence directory](austin_ms3_evidence/). Full per-row data and
  the transformer are DVC artifacts, not GitHub source files.

## Real input audit

| Frozen source | Rows | Fully identical extra rows |
|---|---:|---:|
| Legacy intakes `wter-evkm.json` | 173,812 | 36 |
| Legacy outcomes `9t4d-g238.json` | 173,775 | 26 |
| Current intakes `pyqf-r2dc.json` | 18,518 | 0 |
| Current outcomes `gsvs-ypi7.json` | 18,501 | 0 |

Repeat intakes are episodes, not duplicate animals to remove. Legacy has 13,461
animals with repeat intake rows after exact-record deduplication; current has
649. Legacy intake records reduce to 173,766 unique episode keys after the 36
exact repeats, four invalid/ambiguous intake clocks and six additional rows at
conflicting same-animal/same-time keys. Conflicting timelines remain quarantined;
all 173,812 original intake positions remain in provenance.

The observed legacy episode review has 157,008 closed, cohort-eligible candidates:
81,427 adoption and 75,581 other exit. Separately, 10,114 episodes fail cohort
criteria, 5,419 have unverified/quarantined outcomes and 1,225 have `Rto-Adopt`
semantics reserved for explicit endpoint review. All 157,008 candidates remain
outside train pending identity evidence; the others remain retained review rows.

Current's frozen split counts remain **7,398 train / 5,755 validation / 3,440
test**, with 1,925 previously excluded episodes. The 562 current training censors
all have a known paired snapshot exit after the training cutoff; there are no
unresolved current train episodes. No original legacy split is reused.

Audit details include every field and its missingness, date ranges and parse
failures, DST/offset conventions, animal/episode repeats, outcome ordering,
multiple matches, cross-era coverage and category vocabularies. Examples include
58 current outcome keys with 122 records (not exact duplicates), 17 current exits
before their linked intake and 1,088 outcomes without an exact intake key. These
are diagnostics, not permission to select an arbitrary outcome or invent a censor.

## Identity and official evidence

Frozen legacy IDs are `A` plus six digits; current IDs are four/five-digit text.
Zero literal overlap is not proof of animal independence. Source-qualified
episode IDs are traceability keys only. They are never used to establish that
the physical animals differ. The feature category namespaces also express
unverified vocabulary equivalence, not animal identity.

The [current official description](https://data.austintexas.gov/Health-and-Community-Services/Austin-Animal-Center-Intakes/pyqf-r2dc)
states that ShelterBuddy started on May 5, 2025. The
[official May report](https://services.austintexas.gov/edims/document.cfm?id=453054)
warns of migration-related reporting incompleteness. The four reviewed official
metadata endpoints declare `animal_id` as text but do not document cross-era
number continuity, a conversion, or an attached crosswalk. This limited search
does not prove that no crosswalk exists. No new online animal records replaced
the frozen data. See `official-id-evidence.json` for exact sources and scope.

Current outcomes include 928 linked intake dates before May 5, 2025, so migration
and cross-period stays require identity review. Outcome-only historical links
are retained as quarantine evidence; they do not create new training labels.

## Schema, cohort and labels

- Matrix inputs are exactly the existing eight intake fields: species, intake
  type, intake condition, sex, breed, color, age in days and intake month.
  Source IDs, split, outcome, duration and follow-up information stay outside
  the feature table. Outcome sex/age are never substituted for intake fields.
- `Kitten/Puppy` map to `Cat/Dog`; clear sex/alteration combinations map to the
  shared Male/Female/Unknown meaning. Original values remain recoverable from
  immutable source-file hashes and row indexes. Sterilization is not inferred
  from an outcome record. Only explicit common intake/health terms are shared;
  unverified finer categories retain a source-qualified vocabulary.
- Legacy composite breed/color and current primary breed/color are not silently
  declared equivalent. Legacy age uses the existing day/week/month/year
  approximation; current age comes from intake time minus DOB, with invalid or
  future DOB treated as missing. Months come from Austin-local intake time.
- Cohort semantics are cats/dogs, excluding euthanasia-request and dead/DOA
  intakes. Unknown/mixed exits, multiple outcomes and unreliable timelines are
  retained with exclusion reasons instead of selecting a convenient match.
- Legacy labels are rebuilt from observed exits: adoption=1, recognized other
  exit=2. **No legacy administrative event=0 is created.** A missing outcome is
  unverified, not evidence of still being in shelter. The maximum observed raw
  timestamp is only a reading boundary, not a completeness/follow-up cutoff.
  Closed rows record their actual event time as the known observation endpoint.
- Actual elapsed duration is retained. The inherited static 0.5-day model-time
  floor is documented separately; no new percentile threshold is fitted.

## Frozen evaluation and inherited limitations

Validation/test label CSV bytes, episode membership, animal IDs, event/time and
matrix-row order are preserved. Matrices are regenerated by **transform only**;
the transformer is fitted on active train. New columns may differ from MS2.
The new transformer must accompany a future retrained model; it cannot replace
the old model's transformer even if the column count happens to match.

MS2's unresolved rule used an all-current-snapshot adoption-LOS p99, including
evaluation-period outcomes. It is not rerun, retuned or extended to legacy.
Frozen evaluation inherits 802 unresolved censor labels (174 validation, 628
test) whose in-care status is not newly proven here. Existing minimum-time floor
exceptions are also preserved. Relabeling/removing those rows would create a
different evaluation version; the old version stays available and no test
performance is used to choose a correction.

## Jupiter: pull the reviewed artifacts

Use the draft PR branch and an existing authorized GCP runtime identity with
read access to the Austin remote. Credentials stay outside the checkout/artifacts.
The Python verifier uses the isolated environment installed in the next section.

```bash
dvc pull results/austin_los/austin_merged_competing_v1_review.dvc
.venv-austin-ms3/bin/python -m los_cox_data.verify_merged_artifacts \
  --input results/austin_los/austin_merged_competing_v1_review
```

Read `audit.json` first: current default is a blocked review candidate, not an
authorized legacy-expanded training dataset. The output includes the required
feature/label CSVs, three CSR NPZ matrices, train-fitted transformer and feature
names, plus raw audit, mappings, legacy candidates, source/provenance indexes,
history-link evidence, exclusions and SHA-256 artifact manifest.

## Jupiter: reproduce preprocessing without model training

Use Python 3.12.15 and a separate environment. The version-pinned preprocessing
environment is intentionally isolated from the teammate's shared training/GCP
lock, which is preserved. Do not load the old transformer as part of this step.

```bash
uv venv --python 3.12.15 .venv-austin-ms3
uv pip install --python .venv-austin-ms3/bin/python \
  -r src/data-processor/austin_los/requirements-ms3.lock
uv pip install --python .venv-austin-ms3/bin/python --no-deps \
  -e src/data-processor/austin_los
dvc pull raw/austin_los/raw_austin.dvc \
  results/austin_los/austin_current_competing.dvc
AUSTIN_REVIEW_RUN="$(mktemp -d)"
.venv-austin-ms3/bin/python -m los_cox_data.export_merged_competing \
  --raw-dir raw/austin_los/raw_austin \
  --frozen-dir results/austin_los/austin_current_competing \
  --out "$AUSTIN_REVIEW_RUN/data" --log "$AUSTIN_REVIEW_RUN/stages.json"
.venv-austin-ms3/bin/python -m pytest -q -p no:cacheprovider \
  src/data-processor/austin_los/tests
```

The input inventory rejects newer/different snapshots. Output must be new/empty;
logs cannot overwrite inputs or an existing run log. Stage timings are external
to deterministic data artifacts. They are preprocessing logs, not a Cloud Logging
deployment. Deterministic NPZ headers allow byte-level output comparison.

The restored review snapshot contains 20 files totaling 326,417,477 bytes. Its
DVC directory digest is `9c44872f3d330697e31e20560272cbe4.dir`, under
`gs://ac215-furcast/austin-los/files/md5/9c/44872f3d330697e31e20560272cbe4.dir`.
An isolated consumer began with zero cache objects, fetched 21 objects from GCS
and recovered all 20 files. Manifest hashes, frozen evaluation labels, sparse
matrix readability and the new transformer's sampled transforms passed. This
validates recovery/execution of the review snapshot; it does not clear its
identity blocker or validate an expanded prediction model.

Two independent full exports in the same pinned local environment used Python
hash seeds 0 and 215 and produced byte-identical hashes for all 20 files,
including the transformer, CSVs, CSR archives and audit/manifests. Successful
wall times were 575.727 and 926.330 seconds. The final preprocessing/artifact
test suite passed 91 tests. One earlier development failure and a 900-second
supervisor timeout are retained in local logs and identified in the evidence;
they are not represented as successful acceptance runs.

An authority-reviewed crosswalk can later be supplied with `--crosswalk FILE`.
Its columns are `legacy_animal_id,current_animal_id,status`; valid statuses are
`matched` or explicitly `reviewed_no_current_match`. The latter is a reviewer
assertion requiring evidence, not an automatic inference from absent matches.
Only reviewed candidates can enter train; evaluation-animal overlap, duplicate
episodes, conflicting endpoints and overlapping timelines remain excluded.
Use `--require-release` to return exit 2 when legacy expansion is still blocked.
Future model-training entrypoints should enforce that release check; integrity
verification alone does not authorize mixing the quarantined legacy candidates.
Do not fabricate reviews or infer mappings from names, ID formatting or prefixes.

## Remaining decisions for Jupiter

1. Obtain the authoritative migration crosswalk or documented identity protocol
   establishing which legacy animals can be excluded from frozen evaluation.
2. If legacy censors are desired, obtain source-specific completeness and
   still-in-care evidence. Current cutoff dates cannot be borrowed for legacy.
3. Explicitly settle `Rto-Adopt` against this project's adoption endpoint. The
   official monthly report groups it with returns to owners; this review keeps
   those rows isolated instead of silently changing their label meaning.
4. Decide whether a separately versioned corrected current evaluation should
   replace inherited unresolved/floor assumptions. This PR preserves MS2 and
   proposes no silent replacement.
