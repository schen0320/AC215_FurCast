# Austin v2 verification — 2026-11-10

## Sources reviewed

- `origin/milestone3-gcpsetup`: `3d2e5218ff4dc37e44d57862eb1908c3e1ec3e2c`
  (`docs/pipeline_handoff.md`, scientific trainer/configs/tests).
- `origin/milestone3-runcloud`: `45d6df1734a56162ab53848c05ef6a7ab35b264e`
  (`src/data-processor/austin_los`, B-layer reader interface).
- Reference workflow: https://github.com/dlops-io/ml-workflow

The requested branch spellings `milestone3-setup` and `milestone3-cloudrun`
do not exist on this remote; the names above are the actual branches.

## Changes verified

- Independent component shell/build-push scripts; no workflow-owned common shell.
- No-argument entrypoint opens Bash; CLI argument entrypoint executes uv/Python.
- Fixed v2 image tags and GCS artifact paths; overwrite enabled, caching disabled.
- Three-node DAG passes Collector output to Processor and Processor output to Training.
- raw.zip / clean.zip are data, austin-los-trainer.tar.gz is source, model/ is unpacked model output.
- Training runtime downloads and verifies the source archive and executes trainer.task.
- The source bundle includes the latest trainer, data package, common ZIP module,
  model configurations and frozen ID lists, but no matrix/model binaries or credentials.
- Model output preserves the handoff's preprocessor.joblib and serving schema.
- Old `gcp/` Pipeline and alternate snapshot DAG removed; scientific local product workflow retained.

## Test results

- Host KFP/artifact/entrypoint contracts: **14 passed**.
- Updated scientific runtime, training and Processor suites: **336 passed, 7 skipped**.
  Skipped tests require real DVC-pulled arrays/audit files not included in the test image.
- Scientific tests include all three model smoke tests, actual tar.gz source execution
  with a synthetic clean.zip, ZIP test-file exclusion, repeated flat-output writes,
  Cox path guards, legacy filters and the combined-data preprocessing contracts.
- Workflow Docker compilation completed successfully.
- Collector and Processor container task entrypoints returned help successfully.
- Training controller built a local `/workspace/austin-los-trainer.tar.gz` successfully.
- Shell syntax and `git diff --check` passed.

Initial integration tests exposed a missing common package in runtime-side packaging
and a cross-branch missing `load_aligned_feature_labels` API. Both were fixed. The
reader was added from runcloud while preserving gcpsetup's `load_split(split, src=...)`.
The successful scientific suite above was rerun after both fixes.

## Scope

No new v2 images/code/data were published to GCP during this refactor, and no v2
cloud training/Pipeline was submitted. The previous successful cloud run belongs
to the old layout/images and is not evidence for this new v2 implementation.

Fixed v2 is a mutable working release, not a new immutable DVC data publication.
The current-data rebuild is not the formally approved combined v1 dataset. It
must not be compared as an exact reproduction of frozen v1 production scores.
No production alias, deployment, frozen v1 object, or remote Git branch was modified.
