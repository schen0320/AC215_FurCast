# Clean B → C export — 2026-11-10

[Handoff and exact commands](../../austin_clean_to_training_bundle.md).
Continue PR #11 / `codex/ms3-austin-merged-competing-v1` → milestone3-runcloud.

**Export code and tests are complete. No formal legacy-containing C bundle has
been produced.** Real source data remains unassigned until the specific cross-era
animal-ID relation is resolved. No per-animal review is invented from the team
statement or absence of matching strings.

| Evidence | Result |
|---|---|
| Latest remote target | a19be4434ca5dfd8104922e13455427cb8e382b8 |
| PR starting source | 7bcbadc03e5179626f2ea27c1ae90abff7ef92e4; original C loader functions unchanged |
| Final new export + CLI tests | **51 passed**, pytest 18.12s; process exit 0 |
| Synthetic positive export | Approved toy legacy only; train-only median, full C/processor/row alignment, frozen eval bytes, real C reader and byte reproducibility pass |
| Real source preflight | **exit 2 as expected**, 30.739s; needs_identity_rule |
| Real legacy assignments | 157,008 unassigned / 0 included train |
| Real preprocessor fit / C directory | Not called / not created |
| DVC/GCS new data | No new target, pointer, push or recovery claimed |

The output fixture identities are explicitly synthetic; none were supplied for
real animals. Existing cleaned legacy B, current C, old review, raw snapshots,
models and teammate training are unchanged. Old cleaning/schema verification is
reused; no raw audit, pairing, p99 threshold, split rebuild or model training is
run. Test labels are preserved, never scored for rule selection.

The ID-only investigation checks every raw ID-related field and all current
string values. It distinguishes `id` from `animal_id`, shows within-era shared
IDs and cross-table id collisions, and includes only minimal ID/filename/row
examples specifically requested by the user. No animal names, addresses or full
raw records are published. Current id key semantics inferred from the data are
marked as inference because the official column descriptions are blank. Metadata
fetch failures are recorded; no new animal rows replace the frozen snapshot.

The single missing fact is what Muxin means by shared ID across the two frozen
eras: a specific current field/file or the identity relationship illustrated by
a confirmed old-A-ID → current-animal_id pair. A hand-entered complete crosswalk
is not required from her. Operator-supplied links/evidence can later be derived
from the confirmed rule, then hash-bound and archived verbatim. File presence
or checksum does not itself prove physical animal identity.

Positive export stages only the approved train rows for fit; validation/test only
transform, and their label bytes are copied. History references are never new
training labels. Unresolved identities stay unassigned. If no safe legacy remains,
the code stops before fit instead of publishing a current-only fallback as a
legacy release. Closed observed exits are a selected cohort, not all legacy
intakes; no missing outcome is converted into an in-care/censor assertion.

Exact argv, exits, source hashes and input fingerprints are in the receipts.
`$REPO`, `$TASK` and `$MS2_REPO` replace local paths. The initial preflight is
retained alongside the final-source preflight; both correctly returned exit2
with no fitting/output. No legacy identity review CSV or evidence sidecar was
provided in either real run. Full local logs/metadata working files remain local.
Published logs normalize trailing whitespace and remove local home paths.
