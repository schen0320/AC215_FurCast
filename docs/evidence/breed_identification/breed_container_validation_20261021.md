# Breed container validation — 2026-10-21

Status: **passed locally in Docker Desktop against the currently pinned Breed source**.

## Source and checks

- `team_sources.json` pins Breed commit `9d01a19bcccff8a13d2634a6f585f79c68ae34d8`; the container image copies the matching materialized snapshot from `team_components/breed/`.
- The saved EfficientNet-B3 checkpoint SHA-256 is `bf48b4d645343c2e844a01ea24b1c087b8a2bdc5666a23f2c958b8809f4d2008`.
- All 14 API, prediction-policy, image-orientation, manifest, duplicate, and hash-guard tests passed in the Linux CPU container.
- The image audit decoded and verified all 7,321 active Oxford images. The fixed manifest contains 2,922 train, 730 validation, 3,669 test, and 28 excluded rows across 37 classes; all active image bytes matched their recorded SHA-256 hashes.
- `compose.yaml` provides `breed-tests`, `breed-data-audit`, `breed-evaluate`, `breed-test-evaluate`, and `breed-api` services.

## Evaluation

| Evaluation set | Scored | Top-1 | Top-3 | Macro F1 |
|---|---:|---:|---:|---:|
| Oxford-IIIT Pet fixed test split | 3,669 | 93.84% (3,443) | 99.32% (3,644) | 93.80% |
| External Commons photos | 86 of 95 | 88.37% (76) | 97.67% (84) | 87.55% |

Oxford error analysis reported 226 Top-1 mistakes (6.16%); the most frequent
confusions were Birman/Ragdoll and Staffordshire Bull Terrier/American Pit Bull Terrier.
The external collection is a small convenience sample with uploader-provided labels,
not a representative shelter benchmark or an untouched blind holdout.

## Run evidence and scope

- Run ID: `breed-validation-20261021-5`.
- All Compose services were invoked directly from PowerShell in the order tests, Oxford audit, external evaluation, and Oxford test/error analysis. The bash wrapper `scripts/run_breed_containers.sh` was not invoked in this PowerShell run; the reported results therefore establish the container services, not the wrapper itself.
- Host logs and per-run predictions/figures are in the ignored local folder `artifacts/breed-validation-20261021-5/`. The tracked compact result and hashes are in `breed_identification/reports/milestone2_validation_20261021/`.
- This run evaluates the saved checkpoint; it does not train the model. Raw-archive preprocessing remains a separate Compose command.
