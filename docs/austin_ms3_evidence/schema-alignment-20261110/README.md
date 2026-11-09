# Legacy schema alignment — 2026-11-10

Scope: independent B-layer delivery, not merged-training release. Start with
[the handoff](../../austin_ms3_preprocessing.md). All 157,008 selected legacy
episodes remain `unassigned`; current evaluation is unchanged. No model was
trained or deployed and no new transformer was fitted.

| Stage | Result | Exit | Wall time |
|---|---|---:|---:|
| Schema projection using hash-pinned existing PR #11 review | 157,008 episodes / 8 files | 0 | 54.769 s |
| Second schema projection, hash seed 215 | All 8 files byte-identical | 0 | 50.302 s |
| New reader/mapping/consumer tests together | 94 passed (pytest 11.45 s) | 0 | 13.751 s |
| Actual frozen current B read | 18,518 rows / physical episode order preserved | 0 | See reader receipt; duration not captured |
| New target DVC push | Passed; original snapshots unchanged | 0 | 27.985 s |
| Isolated consumer DVC pull, initially zero cached objects | 9 objects / 8 files, all equal to producer | 0 | 24.916 s |
| Actual Austin B reader + SHA/time/provenance verifier on recovered data | 157,008 rows; exact IDs and order | 0 | 30.888 s |

Command argv, actual local base commit and working-source SHA fingerprints are
in the receipts. Paths are sanitized: `$REPO` means the PR checkout, `$TASK`
means the local task folder, `$MS2_REPO` the frozen baseline checkout. Credentials
are neither copied nor recorded. GCP's quota-project warning is retained in the
push log; push and isolated recovery succeeded.

The first projection imported the initial B reader; the final reader adds
nonblank-ID rejection without converting IDs. The second projection and fresh
recovery use the hardened reader and produce/read the same byte-identical data.
The pre-existing C matrix loader functions remain unchanged.

Source audit, endpoint pairing and prior review artifact validation are reused
from the [previous evidence](../). This round does not recompute raw outcome
pairing, full review matrices or the transformer. Old development failure and
supervisor-timeout logs remain local and described by the previous receipts;
they have not been relabeled as successful runs. A preliminary current-directory
lookup used a missing path, then succeeded at the existing MS2 checkout; this
path correction is explicitly recorded in `b-reader-tests.json`.

Full raw JSON, per-row provenance/CSV, old matrices/models/transformers, the
producer copy, second projection and isolated recovered copy remain outside
Git. The new eight-file data snapshot is available through DVC/GCS; it is not
local-only. Full unsanitized local logs and original recovery working folders
remain local. This evidence directory contains only sanitized aggregate logs
and reports, no animal names, addresses, credentials or raw records.

Code and DVC pointer commit: `b1c00742c656c131c0cb635c0ac3bf775e84b454`. Independent streaming content checks
passed all 18 checks; see `independent-schema-review.json`. Published logs also
normalize trailing whitespace; original local logs remain intact.
