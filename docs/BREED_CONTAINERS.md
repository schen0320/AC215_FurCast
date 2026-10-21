# Breed Identification container handoff

This component follows the team container layout introduced by `whhu58`:

- image definition: `containers/team/breed.Dockerfile`
- locked CPU environment: `containers/team/breed-env/pyproject.toml` and `uv.lock`
- services: `compose.yaml`
- one-command runner: `scripts/run_breed_containers.sh`
- pinned source commit: `team_sources.json`
- evidence: `breed_identification/reports/milestone2_validation_20261021/`

The latest local validation rebuilt the container from the currently pinned snapshot
`9d01a19bcccff8a13d2634a6f585f79c68ae34d8`; its results are summarized below.

The image contains the frozen EfficientNet-B3 checkpoint, the 37-class mapping,
preprocessing/inference code, API/UI, tests, and external validation collection. Oxford
image bytes are not committed; the host supplies them through a read-only mount.

## One command

From the repository root on Docker Desktop or the GCP VM:

```bash
export OXFORD_IMAGE_ROOT=/absolute/path/to/oxford_extracted
bash scripts/run_breed_containers.sh
```

`OXFORD_IMAGE_ROOT` must contain `images/*.jpg`. The host path is mounted read-only as
`/data/oxford`; code lives at `/app`; generated evidence is written through `/outputs`
to a new `artifacts/breed-<timestamp>/` host directory. No developer-specific Windows
path appears in the image, source configuration, or generated CSV reports.

The command performs, in order:

1. materialize the exact pinned breed commit without switching branches;
2. build the locked CPU image;
3. run all unit, API, and data-guard tests;
4. verify hashes and decoding for all 7,321 active Oxford images;
5. score the 95-photo external collection (86 eligible);
6. score all 3,669 frozen Oxford test images and create error analysis.

It refuses to overwrite an existing run directory. Outputs include build/test/audit logs,
per-image predictions, Top-1/Top-3/Macro-F1 metrics, confusion matrix, error cases, hashes,
and `breed-validation-summary.json`.

The runner accepts either a working `python3` command (Linux/GCP) or `python`
(Windows Git Bash), so the same entrypoint is portable across the team environments.

## API and UI

```bash
make breed-api
```

Open `http://127.0.0.1:8000`. `POST /predict-breed` accepts one JPEG/PNG and returns the
Top-3 candidates plus model/data version hashes and an uncertainty assessment. The
container listens only on localhost by default. Set `BREED_PORT` to use another port.

## Raw Oxford preprocessing (separate command)

If starting from the verified `oxford_images.tar.gz` rather than an extracted root, use
the existing team preprocessing service first:

```bash
DATA_ROOT=/absolute/path/containing/archive \
BREED_PREPARED_DIR="$PWD/artifacts/breed-prepared" \
bash scripts/run_preprocessing.sh breed-preprocessing

OXFORD_IMAGE_ROOT="$PWD/artifacts/breed-prepared/dataset" \
bash scripts/run_breed_containers.sh
```

That service verifies the archive and frozen manifest hashes, safely extracts only active
members, audits every image, and exercises the train/validation/test transforms. Its output
is written through a host bind mount; add/version that output with DVC from the host after
the container exits. This preprocessing step is not currently invoked by
`run_breed_containers.sh`.

## Current validation status

The Breed Compose services passed locally on 2026-10-21 as run
`breed-validation-20261021-5`, using the current pinned source snapshot
`9d01a19bcccff8a13d2634a6f585f79c68ae34d8`. All 14 tests passed, the 7,321 active
Oxford images were audited, the 3,669-image test split and external collection were
evaluated, and error analysis completed. In that PowerShell run the services were
invoked individually; the bash wrapper itself was not run. Compact evidence is in
`reports/breed_container_validation_20261021.md` and
`breed_identification/reports/milestone2_validation_20261021/`. Large run-specific
logs/predictions/figures are in the ignored local `artifacts/breed-validation-20261021-5/`
folder; the canonical detailed prediction and error-analysis reports are tracked under
`breed_identification/reports/`.
