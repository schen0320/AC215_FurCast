# MS2 data delivery and runtime

## Default four-module pipeline

The default entrypoint is a batch pipeline. After configuring authorized ADC and
`.env` as described in the [root README](../README.md), run:

```bash
docker compose up
```

`bash scripts/run_ms2.sh` and `make run` invoke the same entrypoint. The pipeline
restores reviewed DVC snapshots into Docker named volumes and runs Adoption,
Austin, Breed and Pawpularity. It does not require host dataset files or a host
DVC installation. It finishes after the batch stages and does not serve a page
on port 8080.

Fresh-volume GCS restoration and the complete 13-stage pipeline have passed on
the validation VM. See [container pipeline validation](CONTAINER_PIPELINE_VALIDATION.md)
for actual logs, sample input/output and verification boundaries. The
[Pawpularity evidence](evidence/ms2/pawpularity-20261022/README.md) records an
additional component-level recovery, training and browser verification run.

Check completion and export outputs:

```bash
docker compose ps -a
docker compose logs complete
docker compose cp complete:/runs ./outputs
```

All 13 stages must exit zero; `complete` prints `Pipeline passed`. A healthy
web response or a successful image build alone does not establish batch success.
The default pipeline pulls data and does not publish generated models to GCS.

## Separate photo web demonstration

The web demonstration uses `compose.photo.yaml`, not the default batch Compose.
It expects the original Pawpularity archive and frozen duplicate-reference files
on the host. On a machine with DVC and GCS support installed, authenticate and
restore those exact pointers:

```bash
gcloud auth application-default login
dvc pull raw/pawpularity.zip.dvc results/pawpularity/reference.dvc
```

Choose a fresh host output directory to preserve previous runs, then launch:

```bash
export FURCAST_RUN_DIR="./outputs/ms2-photo-$(date -u +%Y%m%dT%H%M%SZ)"
docker compose -f compose.photo.yaml up --build -d
```

After preprocessing and training succeed and `photo-app` is healthy, open
<http://localhost:8080>, upload a JPEG/PNG and capture the displayed score.
The API uses the newly generated model and allows up to 300 seconds for a CPU
prediction. Photo engagement is not adoption probability or length of stay.

Inspect this separate workflow with:

```bash
docker compose -f compose.photo.yaml ps -a
docker compose -f compose.photo.yaml logs photo-app
```

The web configuration uses host bind mounts and its own fresh output directory;
it does not automatically consume the default pipeline's named-volume outputs.
Set `FURCAST_PORT` if port 8080 is already occupied. Retain the chosen
`FURCAST_RUN_DIR` when inspecting or restarting that same photo-demo run.

## Optional publication by data owners

Git stores DVC pointers; actual data and model payloads remain outside Git.
Readers only need authorized object read/list access for restoration. Publishing
requires separate write permission and possession of the matching real payloads.
On an authorized owner's machine, `python scripts/publish_data.py` can publish
its reviewed Pawpularity/Adoption targets and independently verify restoration.
It is not required to run the default container pipeline and does not manage
Austin or Breed objects. Preserve competition terms and never commit credentials.

The earlier local Adoption delivery ZIP is an optional handoff archive, not an
input required by the default Compose pipeline. Do not substitute archives or
placeholder directories for the exact DVC snapshots.
