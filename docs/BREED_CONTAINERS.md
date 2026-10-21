# Breed Identification Container Handoff

This contribution supplies the Breed-specific container build definition and
locked CPU environment:

- `containers/team/breed.Dockerfile`
- `containers/team/breed-env/pyproject.toml`
- `containers/team/breed-env/uv.lock`

The image packages the frozen EfficientNet-B3 checkpoint, class mapping,
preprocessing and inference code, API/UI, tests, and external validation
collection. Oxford image bytes are not committed as source files; the host
provides them through a read-only mount.

## Team-level integration dependency

The Dockerfile expects the team container integration to materialize the
versioned Breed source snapshot as `team_components/breed/`. The shared
`compose.yaml`, `team_sources.json`, root Makefile, and runner scripts are
maintained at the team level and are intentionally not changed by this
Breed-only contribution. Therefore, the team one-command Compose workflow is
not independently runnable from this contribution until those shared
integration files include the Breed service.

After integration, the service is expected to mount the host's extracted
Oxford images read-only at `/data/oxford`, write run outputs under a host
mounted output directory, and expose the API only on localhost by default.
The API provides `POST /predict-breed` (JPEG/PNG upload, Top-3 candidates,
model/data hashes, and an uncertainty assessment) and `GET /health`.

## Existing validation evidence

The attached evidence records a previous local Compose validation run on
2026-10-21 using source snapshot
`9d01a19bcccff8a13d2634a6f585f79c68ae34d8`. That run passed 14 tests, audited
the 7,321 active Oxford images, evaluated all 3,669 frozen Oxford test images
and the 86 eligible external photos, and generated error analysis. The
PowerShell run invoked services individually; it did not execute the bash
wrapper itself. This is historical evidence from the integrated local
snapshot, not a claim that the shared runner is included in this
Breed-only contribution.

See `docs/evidence/breed_identification/` for the validation summary and
test log, and `breed_identification/reports/` for detailed model evaluation
outputs.
