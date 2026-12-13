# Container pipeline validation

## Scope and status

The four-module DVC-backed batch pipeline passed a real-data acceptance run on
October 21, 2026. Its entrypoint was `docker compose up`. The original integration
started from remote `milestone2` commit `b6fe964`. The later PR #10 merge acceptance
below includes separate real API/browser checks; the original batch acceptance
did not cover the application.

## Environment and clean-start conditions

The acceptance environment was a Debian x86_64 GCP VM with 4 vCPU and 16 GB RAM.
Old FurCast checkouts, dataset/model payloads and containers were removed. The
acceptance project's data, DVC cache and runs volumes were deleted and recreated.
Only source and DVC metadata were supplied. OS, Docker, SSH and shared Docker
build caches were retained; this was not a fresh OS installation.

An authorized personal ADC file was mounted read-only. Bucket IAM was unchanged.
Credentials were excluded from images, version control and collected outputs.

## Checks completed

- All six selected DVC pointers restored successfully into empty named volumes.
- Restored data matched the DVC snapshots before ingestion or model execution.
- All 13 services completed with exit code zero.
- Adoption validated frozen matrices, trained candidates and evaluated a model.
- Austin rebuilt raw JSON preprocessing and ran its product model workflow.
- Breed audited images/splits and evaluated the restored checkpoint.
- Pawpularity rebuilt prepared photos, trained and predicted a sample image.
- Model stages ran offline with restored inputs mounted read-only.
- Final completion verified unchanged input hashes and inventoried output files.
- Source files recorded in the acceptance image matched the local implementation.
- An earlier restore attempt without authorized GCS access failed and blocked
  downstream execution, as intended.
- Local orchestration and restore checks passed during development.
- The VM was stopped after acceptance; its status was confirmed as `TERMINATED`.

The measured bootstrap-to-completion runtime was approximately 24 minutes
36 seconds. First-time image construction adds time. No new datasets or model
artifacts were published to a DVC remote during acceptance.

## Compact end-to-end evidence

Run `20261021T211610Z-8b93bb63`, launched with `docker compose up`.
The following selected lines are from its captured Compose log; unrelated lines
and terminal formatting are omitted.

```text
restore-1    | 7363 files fetched and 7357 files added
restore-1    | All selected DVC snapshots restored and locally verified.
adoption-evaluate-1 exited with code 0
austin-evaluate-1 exited with code 0
breed-evaluate-1 exited with code 0
pawpularity-train-1 exited with code 0
pawpularity-sample-1 exited with code 0
complete-1             | Pipeline passed. Run: 20261021T211610Z-8b93bb63
complete-1 exited with code 0
```

Small input-to-output example from the same run: preprocessing produced
`pawpularity/bundle/Pawpularity_Photos_300.zip`; the sample stage extracted the
following member to `pawpularity/sample.jpg` and passed it to the newly trained
model. The saved `pawpularity/sample-prediction.json` contains:

```json
{
  "source_member": "train/0018df346ac9c1d8413cfcc888ca8246.jpg",
  "prediction": {
    "pawpularity_prediction_raw": 49.57837232096679,
    "display_score_1_100": 49.57837232096679,
    "meaning": "Estimated photo/profile engagement; not adoption probability."
  }
}
```

This is a training image used to verify execution, not an independent accuracy
test. Paths above are relative to the run directory inside the `runs` volume.

## Delivery boundaries

Adoption reuses prepared feature matrices; its raw feature preprocessing is not
rebuilt by this pipeline. Breed reuses its saved checkpoint and does not retrain.
The Pawpularity sample is a training image and demonstrates execution only.

New development test scripts, full batch-run logs, metrics exports and per-run
batch evidence are archived locally outside this checkout; selected excerpts are
included here. This document is the only new validation document submitted with
the pipeline implementation. Existing tests and reports already present in the
base branch are preserved.

Packaging cleanup removed the optional host-data runner and its documentation;
its unused Dockerfile copy reference was removed accordingly. The default DVC
pipeline's model commands and dependency graph are unchanged. After cleanup,
Compose configuration, Dockerfile input references and remaining source links
were checked locally; the full cloud model run was not repeated for packaging.

For setup, execution, data versions and output inspection, see the root README.

## PR #10 merge acceptance

The merge candidate `5bd239a5880dfd554ce6e08d60496e7f24dc1ab4` combines
`milestone2` at `ccb5f0d` with PR #10 at `9185d38`. The duplicate ZIP fix was
resolved by preserving the existing same-filesystem implementation and English
comment. The photo API prediction limit is 300 seconds. Subsequent upstream
commit `0f542a6` changed documentation, evidence and ignore rules only; its
changes were integrated without changing the tested runtime code.

Local Docker was unresponsive, so real execution used the existing authorized
GCP VM. A separate checkout and empty data/cache/runs volumes were created.
`docker compose up` completed run `20261021T225831Z-5b28902c`: all 13 stages
exited zero, restored DVC inputs passed verification, and the final completion
record inventoried 127 output files. Runtime was approximately 24 minutes
7 seconds, excluding image construction. All 160 source files recorded in the
acceptance image match the merged implementation.

The merged photo API and Breed API were then started separately against those
artifacts. Both served their HTML pages and health endpoints; Breed returned a
real image prediction. Photo requests with malformed images, unsupported content
types and excessive sizes returned HTTP 400, 415 and 413 respectively.

A real browser selected raw image
`train/0007de18844b0dbbb5e1f607da0606e0.jpg` and submitted an assessment.
The recorded browser run had one assessment POST, HTTP 200 and no JavaScript
exceptions. Its response score `41.179492146689036` matched CLI inference;
the page displayed `41.2/100`. The sample is a training image and verifies
execution only. These standalone API checks do not claim an additional full
`compose.photo.yaml` preprocessing/training run.

Detailed batch-run logs are archived locally outside Git. The selected photo
API/browser evidence is included under
`docs/evidence/ms2/pawpularity-20261022/`. The VM was stopped after acceptance.
Current batch and separate photo-demo commands are documented in
`ms2_delivery.md` and the root README.
