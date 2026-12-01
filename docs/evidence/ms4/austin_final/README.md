# Austin MS4 final evidence

Read the [main report](../../../austin_ms4_training.md) and [commands](reproduce.md).

- [Recent full Cox refit](recent_full_refit.json), [validation table](cox_validation.csv),
  [internal alpha path](internal_alpha_path.csv), [training risk sets](recent_riskset_support.csv).
- [Selection frozen before test](selection.json), [pre-final historical-results audit](status_audit.json).
- [Selected final-test results](test_results.json), [Cox table](cox_test.csv),
  [LightGBM table](lgbm_test.csv), [run records](executions.json).
- [Production configuration](production.json): a separate version, not promoted by this experiment.
- Test diagnostics: [Cox d0](cox_test_deciles_d0.csv), [Cox d30](cox_test_deciles_d30.csv),
  [LightGBM d0](lgbm_test_calibration_d0.csv), [LightGBM d30](lgbm_test_calibration_d30.csv).

All payloads are aggregates, metadata or hashes. The private selection manifest, complete
logs, trusted model/preprocessor binaries and restored data remain local. No individual
predictions or raw records are published. The public selection is a sanitized historical
record, not a runnable manifest pointing to somebody else's local files.

The held-out test has now been consumed by the selected Cox and unweighted LightGBM
versions. Preserve these results. Do not rescore rejected candidates or tune against test.
