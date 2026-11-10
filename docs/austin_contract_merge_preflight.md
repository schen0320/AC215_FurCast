# Austin legacy/current merge contract: implementation and preflight

> Muxin has confirmed 90 columns, May 5 local end-of-day, and retention of current records. The formal dataset and verification handoff is now [combined_competing/v1](austin_combined_competing_v1.md). This page preserves the earlier diagnostic scenarios; its pending-decision wording describes that historical preflight.

**This is a non-published preflight for Muxin's merge contract.** The exporter, contract-specific legacy censoring, combined-path publication support, and real-data aggregate preflight are implemented on PR #11. No DVC target or GCS release was created. Current `validation`/`test` labels and IDs remain frozen. The next release step waits for Muxin's decisions below.

- Branch: `codex/ms3-austin-merged-competing-v1` (PR #11, target `milestone3-runcloud`).
- Spec: [`legacy_current_merge_spec.md`](../src/model-training/austin_los/docs/legacy_current_merge_spec.md), remote spec commit `f445d9e3e8ab9356ff45be1c193dc0b57a28bef3`.
- Source-data baseline: MS2 `5b957962138e17f7b745d518da944a98d2f11055`.
- Preview output: local only, `merge-contract-20261110/real-preflight/`; it is not a release target and must not be pulled as such.
- No raw animal-level rows, animal names, addresses, credentials, model training, or deployment are part of this handoff.

## Implementation

`los_cox_data.contract_legacy` adapts the already-audited legacy episode universe to the new contract without editing raw inputs or the old B/C snapshots. It selects the nearest same-animal outcome strictly after an intake and strictly before the next intake. Adoption is event 1; other recognized exits, including `Rto-Adopt`, are event 2. Same-clock duplicate rows with the same cause form one outcome; conflicting causes and invalid timelines remain excluded. It preserves original IDs, source row references, and source-specific animal keys. Cross-system identity remains unidentifiable and is not a release prerequisite under this spec; source prefixes only scope within-system checks.

An unmatched eligible intake is labelled event 0 at the explicit May 5, 2025 administrative cutoff **as a contract assumption**. It does not assert that the animal was still in care. Later outcomes are not used to extend that window; any censored interval spanning a later intake is counted and disclosed. Current labels are not re-split or re-labelled. The existing `competing_split(raw, CURRENT_CUTOFFS)` helper is applied only to legacy rows, then the legacy cutoff is applied; `CURRENT_CUTOFFS` is unchanged.

The prepared-array path reuses `fit_competing_preprocessor`: fit uses only the proposed combined training rows, and validation/test are transform-only. Frozen evaluation labels are copied and checked byte-for-byte. The publication script keeps the old current default and supports an explicit combined source and DVC pointer; tests stub external Git, DVC, and GCS calls. Actual publication is gated by a confirmed audit, clean matching DVC pointer, frozen split IDs, and a verified absent destination.

## Real-data preflight results

The run used pinned MS2 raw data, frozen current C and the previously reviewed legacy episode/provenance inputs. The legacy pairing tables were reused from a local cache only after its recorded input and builder hashes matched; no raw-data rewrite or fresh upstream download occurred. The three real preflight scenarios completed with exit code 0 in 165.785 seconds. These are local preview packages, not formally released data.

| Scenario | Current rows retained in train | Legacy rows in train | Combined train / validation / test | Legacy event 1 / event 2 / assumed censor |
|---|---:|---:|---:|---:|
| Keep all current train rows, May 5 end-of-day cutoff | 7,398 | 159,512 | 166,910 / 5,755 / 3,440 | 81,445 / 76,823 / 1,244 |
| Exclude only exact May 5 current intake rows already in train, end-of-day cutoff | 7,359 | 159,512 | 166,871 / 5,755 / 3,440 | 81,445 / 76,823 / 1,244 |
| Keep all current train rows, May 5 midnight cutoff sensitivity | 7,398 | 159,512 | 166,910 / 5,755 / 3,440 | 81,445 / 76,821 / 1,246 |

For all scenarios the frozen validation and test episode IDs, order, and label bytes are unchanged. The preview applies the source-specific cutoff and records the assumed censoring; 37 active legacy censors overlap a later intake in the current end-of-day scenario. Those rows are retained and flagged because the contract says censor at the administrative date; this is a limitation Muxin should consider when interpreting LOS.

At midnight, two legacy outcomes dated May 5 after 00:00 are outside the observation window and become censors: the event 2 count falls by two and event 0 rises by two relative to end-of-day. The legacy source audit found raw outcome timestamps through 07:22 local on May 5, while legacy intake timestamps ended May 4 at 23:44 local. Therefore “May 5 cutoff” requires choosing midnight versus end-of-day; neither is silently assumed for release.

The resulting preview matrices are `166910×90`, `5755×90`, `3440×90` when retaining all current train rows, or `166871×90`, `5755×90`, `3440×90` when excluding the 39 exact-May-5 current train rows. The complete ordered baseline/preview feature name lists, aggregate migration-window counts, and scenario receipts are in the [sanitized preflight summary](austin_ms3_evidence/merge-contract-20261110/preflight-summary.json).

### Current migration-candidate diagnostics

The current intake snapshot has no explicit, documented migration marker in its available field names or structured categories. The raw intake table has 18,518 rows and dates from May 4, 2025 to October 11, 2026; May 5 is not the snapshot's peak day and its 42 records are not all midnight timestamps. No date-window record is labelled a confirmed migration record.

| Inclusive America/Chicago intake-date window | Intake records | Exact frozen current train | Already excluded | Frozen validation/test direct records |
|---|---:|---:|---:|---:|
| May 5 only | 42 | 39 | 3 | 0 |
| May 4–6 (±1 day) | 80 | 76 | 4 | 0 |
| April 28–May 12 (±7 days) | 316 | 289 | 27 | 0 |
| April 5–June 4 (±30 days) | 1,451 | 1,348 | 103 | 0 |

Nonzero daily intake counts from May 4 through May 14 are: May 4=6, May 5=42, May 6=32, May 7=55, May 8=47, May 9=32, May 10=50, May 11=9, May 12=43, May 13=45, May 14=89. The broad ±30-day set is only a sensitivity window, not a proposed migration label. The outcome table also has four records with `intake_date` within ±30 days that have no exact frozen intake episode; their four current animal IDs occur in frozen validation later. Removing such animal IDs wholesale would change validation membership. No records were changed by this diagnostic.

### Feature schema

The original current C has **86** fitted columns. The combined-train preflight produces **90** columns. There are four added one-hot columns: `cat__breed_at_intake_Unknown`, `cat__color_at_intake_Unknown`, `cat__intake_condition_Unknown`, and `cat__intake_type_Other`. No old name disappears, but the ordered list changes: only 12 of 86 baseline names occupy the same position. The new preprocessor is paired to these 90 columns; it cannot be paired with the old 86-column model/preprocessor. This is not forced to 86 by dropping legacy categories.

## Decisions needed before release

Please confirm together:

1. **Migration handling:** which source fields or membership rule identify migration records, and whether those records should be excluded or retained. Date-window counts above are diagnostics only. If the intended rule is exact May 5 intake-date exclusion, confirm that explicitly; its current-train effect is 39 rows. Confirm how to handle outcome-only migration candidates because whole-animal exclusion would remove four frozen validation episodes.
2. **May 5 censor clock:** use local midnight (`2025-05-05T00:00:00-05:00`) or end of day (`2025-05-05T23:59:59.999999-05:00`) for legacy unmatched episodes. In either case, the event-0 interpretation remains an administrative contract assumption, not observed in-care status.
3. **Feature contract:** accept the measured 90-column ordered schema and account for the new model/API input width, or specify a concrete compatible mapping/feature rule. The old preprocessor/model is incompatible with the combined preprocessor and must not be reused.

Until these decisions are recorded, `release_ready` remains false. No final DVC pointer, GCS publication, fresh-cache DVC restore, or real training-loader release check has been performed. Once confirmed, the follow-up is to regenerate the preview with those explicit decisions, run the real loader, create a new versioned DVC target, push it to the Austin remote, restore into an isolated empty cache, compare hashes/readability, and then run the combined publication script. Existing current, legacy, MS2, and prior review targets remain untouched.

## Verification receipts

The local run records and full logs are under the task handoff folder, not in Git. Recorded final focused suite results: 35 legacy-contract tests, 18 merge-plan/export tests, and 17 publisher tests passed. The tests use synthetic fixtures for preprocessor fitting and publication stubs; they do not train a model or upload data. See the local run receipts for exact commands and test source hashes.
