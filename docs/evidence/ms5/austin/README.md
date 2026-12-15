# Austin M5 workflow evidence

## Main verification: December 13, 2026

The following evidence belongs to main commit `9e38bd6b26bf1fa3adadcdf7ea8900e3260cfc13`.

| Capability | Evidence | Result and limitation |
|---|---|---|
| Code-triggered real-data preprocessing, training and evaluation | [Actions 49156589301](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589301) | Real historical replay completed; both candidate model binaries generated |
| Repeated real-data check | [Actions 49157067151](https://github.com/schen0320/AC215_FurCast/actions/runs/49157067151) | `skipped_no_meaningful_change`; no duplicate model fit |
| Ineligible candidate held back | Training run `gate.json` | Historical replay and missing verified incumbent prohibit deployment |
| Application CI/CD | [Actions 49156589405](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589405) | Main CI and GKE release succeeded on retry; existing model versions retained |
| Automatic new-model promotion | No successful main evidence | Still requires independent evaluation support, verified incumbent, passing metrics and ML identity/configuration |
| Main rollback rehearsal | Release job step | Skipped; the successful deployment reports `rollback: not_needed` |

### Training artifact

Download `austin-ms5-49156589301` from the training run's Artifacts. Its internal run ID is `20261213T195859Z-cd4c0a4f`.

- `real-historical-replay/runs/<run_id>/run.json`: `simulated=false`, `historical_replay_completed`, commit, source and cohort audit.
- `metrics.json`: candidate scores and `incumbent: null`.
- `gate.json`: `eligible_for_deployment=false` and reasons.
- `candidate/cox_cs/local/` and `candidate/lgbm/local/`: models, preprocessors, schemas and fit provenance.

Current data contains 9,742 training episodes, 3,562 validation episodes and 1,025 historical evaluation episodes. LightGBM additionally uses the legacy training adapter. Evaluation admissions are August 2026, with outcomes observed through November 30, 2026. Historical test animals are excluded from fitting, not from replay evaluation. No baseline comparison or paired-bootstrap improvement claim is supported by this main run.

The second real run's artifact is `austin-ms5-49157067151`; its report identifies run `20261213T200441Z-3be5aa32` and status `skipped_no_meaningful_change`.

### Application release artifact

In the successful retry of the application run, download `gke-release-9e38bd6b26bf1fa3adadcdf7ea8900e3260cfc13` (artifact ID `16695330210`). The earlier failed attempt has a separate artifact with the same name.

`rendered/rollout/result.json` reports `deployed_and_healthy`, `rehearsal=false`, and `rollback=not_needed`. `deploy.log` and `verify.log` record rollout and public BFF health checks. This does not prove model prediction quality or authenticated business-write paths.

### Retention and reproducibility limits

Main candidate/report artifacts have 14-day retention; compact fingerprint/batch state has 90-day retention. Main replay did not configure a GCS prefix. Raw snapshots and processed arrays existed on the runner but were not included in its report artifact or permanently archived to GCS. The main run therefore does not provide a complete durable dataset archive.

## Historical records

The existing JSON records below retain their original dates and execution scopes. They are not evidence that their operations ran on the current main commit:

- [summary.json](summary.json): earlier rolling-window prototype.
- [task-workflow-verification.json](task-workflow-verification.json): local/container and GCS checks of the frozen-month task implementation.
- [historical-replay-verification.json](historical-replay-verification.json): December 8 real historical comparison and GCS archive.
- [github-actions-verification.json](github-actions-verification.json): earlier simulated Actions execution.

These records must not be relabeled as new independent promotion evidence. Current operation and limitations are documented in the [workflow runbook](../../../../src/ml-workflow/austin_los/README.md) and [integration guide](../../../M5_ML_WORKFLOW_INTEGRATION.md).
