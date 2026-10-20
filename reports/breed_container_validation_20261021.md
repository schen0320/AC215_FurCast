# Breed container packaging validation — 2026-10-21

Status: **implementation ready; Docker/GCP runtime execution pending**.

## Checks completed

- `team_sources.json` pins breed source commit `5829faa53ddcd472a16d95919b679c845286438e`.
- `scripts/sync_team_sources.py` materialized that exact commit without changing branches.
- Materialized checkpoint SHA-256 is `bf48b4d645343c2e844a01ea24b1c087b8a2bdc5666a23f2c958b8809f4d2008`.
- All 14 tests passed when executed from the pinned snapshot.
- Both the module and Linux CPU container `pyproject.toml`/`uv.lock` pairs passed `uv lock --check --offline`.
- `compose.yaml` parsed successfully and exposes `breed-tests`, `breed-data-audit`,
  `breed-evaluate`, `breed-test-evaluate`, and `breed-api`.
- Source/config/documentation scans found no developer-machine absolute path outside
  deliberately retained historical evidence; the current reports were regenerated with
  portable `archive_member` values.
- `git diff --check` passed.

## Real model results

The current checkpoint and code were executed outside Docker because Docker is not installed
on this workstation. Oxford test: Top-1 93.84%, Top-3 99.32%, Macro F1 93.80% on 3,669
images. External Commons: Top-1 88.37%, Top-3 97.67%, Macro F1 87.55% on 86 eligible
images. Full evidence is under
`breed_identification/reports/milestone2_validation_20261021/`.

## Required final runtime check

On Docker Desktop or the GCP VM, set `OXFORD_IMAGE_ROOT` and run
`bash scripts/run_breed_containers.sh`. A successful run must end with `exit_code=0` in
the generated `status.txt`. Until that evidence exists, do not describe the updated container
image itself as executed successfully.
