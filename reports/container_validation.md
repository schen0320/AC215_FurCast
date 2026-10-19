> Historical reference-only evidence. The current default uses actual team branches; see [team_container_validation.md](team_container_validation.md).

# Container validation — 2026-10-19

Validated locally using Docker Desktop on Apple Silicon. Pawpularity is excluded from the workflow.

## Checks

- uv dependency lock, environment installation and Linux image build succeeded.
- Final-image test suite: 34 discovered, 32 passed, 2 existing real-output tests skipped because their default results path is absent. Full output: [container_tests.txt](container_tests.txt).
- Synthetic five-service training and five-service saved-model reuse completed successfully.
- Real-data saved-model reuse run real-model-reuse-001: all five services exited 0 and reproduced exactly the training-run validation/test metrics without fitting or writing new weights.
- Fresh inference container loaded a saved bundle and produced four predictions without training. [Synthetic input/output example](container_sample.json).
- Missing-input check returned exit 1, blocked training, and retained failure logs.
- Full real-data prepared-mode pipeline real-baselines-002: preprocessing/preflight and all five baseline services exited 0. [Run logs](container_run.txt), [container exit states](container_status.txt). Full artifacts: artifacts/real-baselines-002/ (ignored by Git).
- Local Python suite, Compose configuration validation, shell syntax and git diff whitespace checks passed.

## Real-data reference results

These are newly trained CPU reference models, not previously trained teammate models. No hyperparameters were selected using test results. An early run was interrupted during engineering verification; real-baselines-002 is the complete successful training run.

| Task | Train rows | Test eligible rows | Test accuracy | Test balanced accuracy | Test macro-F1 |
|---|---:|---:|---:|---:|---:|
| oxford | 2897 | 3669 | 0.0946 | 0.0953 | 0.0938 |
| stanford | 9490 | 8550 | 0.0491 | 0.0475 | 0.0444 |
| adoption | 6931 | 2311 | 0.3241 | 0.2628 | 0.2491 |
| austin-legacy | 132815 | 12929 | 0.7455 | 0.4994 | 0.4361 |
| austin-current | 7174 | 3049 | 0.8052 | 0.4960 | 0.4786 |

Adoption test MAE: 1.1147; quadratic weighted kappa: 0.2082.

Austin current predicts all-exit LOS >30 days among horizon-known records; it excludes 590 early-censored validation rows and 391 test rows. It is not a competing-risk survival model or adoption-time model. Excluding early censoring can bias evaluation. Austin balanced accuracy near 0.5 shows the limited value of these reference models despite higher ordinary accuracy. The simple image-feature models also have low accuracy; container success is not evidence of product readiness.

## Data compatibility and remaining scope

The shared Drive starter has data/preprocessor artifacts rather than prediction models. Its current Austin matrices use the older binary schema; the import helper rebuilds current labels and train-fitted matrices from the frozen source snapshots. Oxford and Stanford image parts were restored and verified against existing SHA-256 checksums.

Prepared-mode validation reuses historical Oxford/Stanford/PetFinder/legacy preprocessing and rebuilds current Austin. A full raw-mode run across all four sources was not performed: the provided Drive folder does not include all original Stanford/PetFinder archives required by that route. Raw-mode wiring is provided, with strict required-stage checks. Screenshots, frontend/API work and integration of teammates’ different model formats remain outside this container task.

See [CONTAINERS.md](../docs/CONTAINERS.md) for exact run commands, data layout, model parameters and reuse constraints.
