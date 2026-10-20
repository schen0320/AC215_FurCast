# Actual team branch container integration — 2026-10-19

This report supersedes the earlier reference-model workflow as the default. Those reference metrics do not describe the team models. This historical three-component run excludes Pawpularity; the current default includes it. See pawpularity_container_validation.md and adoption_breed_preprocessing_validation.md for later validation.

## Pinned source commits

- breed: `origin/breed-identification` at `7d3c40c9f50016e2033ec4ade9ff900189881cc4`.
- adoption: `origin/adoption_prediction` at `b9963610dcb34ed41d45a62e66f0200b2df73233`.
- austin: `origin/aurfu-LOS-predict` at `d9b918e2b2dc6d1c037c46dffc776095587f1865`.

## Verified execution

- Actual team training run: artifacts/team-real-001. All six services exited 0: released breed model evaluation; adoption training plus frozen test evaluation; Austin raw snapshot preprocessing, EDA, baseline training and validation evaluation.
- Actual saved-model run: artifacts/team-reuse-001. All six services exited 0. Adoption model hash and test metrics are identical to the training run. All four Austin joblib hashes and validation metrics are identical. Baseline models were not refitted in reuse mode.
- Breed webpage GET /, GET /health and real-image POST /predict-breed returned successfully from a local container. The API weights SHA-256 matches the branch provenance exactly. [Prediction response](team_api_example.json).
- Branch software tests in disposable containers: Adoption 17 passed; breed 12 passed; Austin pytest 48 passed, 2 real-output checks skipped because no data mount was provided in the test-only container.
- Each image built successfully with its locked environment. Breed uses an additional CPU-wheel lock preserving core library versions; Austin includes the compiler required for Linux ARM survival dependencies.
- Compose configuration, shell syntax and git whitespace checks passed.

## Actual model results

- Breed: 95 archived external photos, 86 scored; Top-1 88.37%, Top-3 97.67%. This reproduces the branch external report, not a newly computed full Oxford test. The released branch reports Oxford test Top-1 93.84%; its original test was inspected during development, as documented by the owner.
- Adoption: frozen internal test AP 0.6000, ROC-AUC 0.6142, F1 0.6506. Target is AdoptionSpeed in {3,4}, not five-class adoption categories or exact waiting days.
- Austin CS-Cox: validation 90-day Brier 0.212459; Brier skill score 0.163194. Original lookup, CS-Cox, Ridge days and complete-followup Ridge implementations all ran. Targets and censoring remain those defined by the branch.

## Evidence and limits

- [Training container statuses](team_container_status.txt), [training logs](team_container_run.txt), [saved-model statuses](team_reuse_status.txt).
- [Adoption tests](team_adoption_tests.txt), [breed tests](team_breed_tests.txt), [Austin tests](team_austin_tests.txt).
- Inputs, individual predictions and model files remain under ignored artifacts/; source branch snapshots are regenerated from team_sources.json into ignored team_components/. No branch was switched or merged.
- B3 weights were reused unchanged. Adoption and Austin model files are not committed on their branches; the initial integration reproduced their training from original code, then validated saved-model reuse.
- Raw Austin preprocessing was executed inside its actual branch environment. Adoption uses the exact hash-checked prepared data. No complete raw Oxford/Stanford/PetFinder ingestion run was claimed. Stanford has no separate deliverable model in these three branches and is not substituted by a reference classifier.
- The Austin default route runs baseline preprocessing/EDA/train/evaluate. Optional product_v1 landmark/snapshot analyses in that branch remain available as separate commands, not part of the default route.

See [TEAM_CONTAINERS.md](../docs/TEAM_CONTAINERS.md) for the corrected default command, source layout, model reuse and upload demo.
