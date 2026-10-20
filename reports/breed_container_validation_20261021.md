# Breed container packaging validation — 2026-10-21

Status: **passed in Docker Desktop**.

## Checks completed

- `team_sources.json` pins breed source commit `5829faa53ddcd472a16d95919b679c845286438e`.
- `scripts/sync_team_sources.py` materialized that exact commit without changing branches.
- Materialized checkpoint SHA-256 is `bf48b4d645343c2e844a01ea24b1c087b8a2bdc5666a23f2c958b8809f4d2008`.
- All 14 tests passed inside the built Linux container, including the upload API,
  uncertainty policy, EXIF orientation, manifest, duplicate, and hash guards.
- Both the module and Linux CPU container `pyproject.toml`/`uv.lock` pairs passed `uv lock --check --offline`.
- `compose.yaml` parsed successfully and exposes `breed-tests`, `breed-data-audit`,
  `breed-evaluate`, `breed-test-evaluate`, and `breed-api`.
- Source/config/documentation scans found no developer-machine absolute path outside
  deliberately retained historical evidence; the current reports were regenerated with
  portable `archive_member` values.
- `git diff --check` passed.

## Docker runtime evidence

- Run ID: `breed-validation-20261021-4`; final `exit_code=0`.
- Image ID: `sha256:010ed93833cb826c8a3846a22c113ebea6d82e603a0f23c5adb65bf7ac249c20`.
- Runtime: Linux/amd64, Python 3.12.15, PyTorch 2.11.0+cpu,
  torchvision 0.26.0+cpu.
- The audit decoded and hash-verified all 7,321 active Oxford images and confirmed
  2,922 train, 730 validation, 3,669 test, and 28 excluded rows across 37 classes.
- Oxford test: Top-1 93.84% (3,443/3,669), Top-3 99.32%
  (3,644/3,669), Macro F1 93.80%.
- External Commons: Top-1 88.37% (76/86), Top-3 97.67% (84/86),
  Macro F1 87.55%; 95 downloads were verified and 86 were eligible.

The command used the documented one-command entrypoint with a read-only Oxford mount.
Detailed per-image artifacts remain in the canonical report directories; this tracked report
keeps only the compact reproducibility evidence instead of committing another duplicate output
set.
