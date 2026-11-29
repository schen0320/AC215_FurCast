# Cox remaining-stay recalibration evidence

The [main report](../../../../austin_ms4_training.md) compares the temporal arms in one table.
[Reproduction commands](../reproduce.md) keep this experiment separate from the served reference.

- [Summary](summary.json): source commits, current-only v1 data version, 86-column pairing,
  cutoffs, recensoring, animal exclusions, metrics, artifact hashes and recorded checks.
- [Comparison CSV](comparison.csv): full-precision results with distinct reference/control roles.
- [Historical served-reference receipt](served_reference_check.json): the verified d0/d30
  values 0.363571 / 0.568858 and M1 median/bound equality; it is not a new execution.
- [Daily risk-set support](daily_riskset_support.csv): only 3 episodes remain at risk at day 90.
- Deciles: [original d0](deciles_original_baseline_d0.csv), [recent d0](deciles_recent_baseline_d0.csv),
  [original d30](deciles_original_baseline_d30.csv), [recent d30](deciles_recent_baseline_d30.csv).
- [File checksums](SHA256SUMS.txt).

The reference used all original train and validation-selected alpha. The temporal model instead
selected alpha inside train and used outcomes known by October 1. Its two arms share coefficients,
offsets, alpha and preprocessor; only Breslow baselines change. They are not directly paired
against the served reference. Both median calibration points improve, but ranking decreases
slightly and survival Brier is not uniformly better. Retain the candidate without promotion.

The frozen representation/cohort is retrospective; historical ingestion availability is unknown.
Tiny lower-bound subgroups use an unnormalized IPCW estimator that can exceed 1, not a literal
probability. API median/bound and model reload checks were exact; raw transforms/probabilities
used numerical tolerances. An independent audit used the existing compatibility loader after
an audit-only legacy-alias failure; formal run01 succeeded. Test targets were not loaded/scored.

Only aggregates and hashes are included. Source names are task-relative provenance references,
not repository links. Models, row-level predictions, raw data and complete logs remain local.
