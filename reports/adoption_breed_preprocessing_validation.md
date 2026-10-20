# Adoption and Breed preprocessing validation — 2026-10-19

Implemented `compose.preprocessing.yaml`, adapters, and `scripts/run_preprocessing.sh`. Default team runner executes this before model stages and supports `ADOPTION_DATA_DIR` for reviewed matching inputs. Existing Dockerfiles/locked images are reused; no environment installation occurs at runtime. Both preprocessing containers have no runtime network, read-only roots and inputs, and writable result mounts.

Verified with actual Docker runs:

- Oxford official archive SHA-256 checked; 7,321 active files restored, individually hashed and decoded using the pinned branch audit. Frozen 37-class split: 2,922 train / 730 validation / 3,669 test; 28 excluded. Train/validation/test transformations produce finite `(3,300,300)` tensors, and original saved B3 inference succeeds for one image per split. Dataset cached under `artifacts/breed-prepared`. No complete Oxford test rerun or retraining is claimed.
- Adoption prepared snapshot passed its original nine-file SHA-256, matrix, target, and group isolation checks. Train `(6931,290)` and validation `(2311,290)`. Report records `mode: prepared`, `raw_rebuilt: false`.
- Negative raw-input check exited 1 and named missing train/test CSVs, lookup CSVs and original image directories. Evidence: `artifacts/adoption-missing-raw-check/adoption-preprocessing.log`.
- Full default integration `RUN_ID=preprocess-integration-001 bash scripts/run_containers.sh` exited 0: both preprocessing checks passed, then all seven model workflow services exited 0 (saved-model reuse).
- Shell syntax, Python compilation and `git diff --check` passed.

Initial standalone evidence: `artifacts/preprocessing-verified-001/`; successful image cache was moved to `artifacts/breed-prepared/` without duplication. Integrated evidence: `artifacts/preprocess-integration-001-preprocessing/` and `artifacts/preprocess-integration-001/`.

Correction after directory inspection: original train/test CSVs and category mappings are present under starter/raw/petfinder_adoption; full original images are absent. The current model is tabular and does not require photos for training or inference. A CSV-only rebuild using frozen image audits still needs to be wired and verified. Pending: the full raw-image audit path has not been rerun. Supplied Drive parts contain processed default photos. Kaggle URL identifies the official competition, but this machine has no Kaggle CLI or standard credentials, and the unauthenticated API probe returned 404. The implemented raw pipeline has not been verified against the full official dataset. New ZIP timestamps can change the generated audit hash; the original model snapshot guard remains strict and must not be bypassed. Review any rebuilt snapshot differences before adoption.
