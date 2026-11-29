# FurCast distributed inference

## Repository audit

Base [a85b27f](https://github.com/schen0320/AC215_FurCast/commit/a85b27fc2c1cdcc5460e7e2a1e4a33e73cedab94) heads `milestone3`, `ms3-FE`, and `ms4-FE`. `milestone3-runcloud` is an ancestor four commits behind. The comparison covered all 20 listed branches, including older Breed, Adoption, Pawpularity, Austin, containerization, and repeatability workstreams. The base has the integrated MS3 routes and Austin Cloud Run code. The divergent model and MS2 infrastructure branches have workstream-specific changes on older bases.

| Component | Existing implementation reused | Added on the feature branch |
| --- | --- | --- |
| Breed | `BreedPredictor`, Oxford preprocessing, checkpoint metadata, top-three and uncertainty policy | Startup loading in a FastAPI worker and a locked Linux CPU environment with the same Torch and TorchVision versions |
| Pawpularity | EfficientNet encoder, artifact checksums, image preparation, and Ridge scoring | Reusable persistent predictor. The MS3 CLI still calls the same preprocessing and scoring code |
| PetFinder Adoption Speed | Saved estimator, fitted threshold, sparse matrices, and feature name checks | Persistent estimator and preloaded train/validation matrices |
| Austin | Cloud Run Cox and LightGBM inference, Austin schema, and compatibility checks | FastAPI adapter, startup smoke, and independent VM image |
| HTTP and infrastructure | MS3 upload limits and validators, DVC artifact pointers, GCS and Artifact Registry | Gateway, isolated Compose runtime, Pulumi stack, release scripts, and CI |

The MS3 module API keeps its existing endpoint names and subprocess behavior. The original Breed standalone UI and Austin Cloud Run deployment are still valid entry points. The Gateway also serves the existing Breed upload page and supports its same-origin `/predict-breed` request.

## Architecture

```mermaid
flowchart TB
    U["Browser or API client"] --> T["IAP TCP tunnel"]
    T --> G["Gateway VM · FastAPI"]
    G -->|"Private VPC"| B["Breed VM"]
    G -->|"Private VPC"| P["Pawpularity VM"]
    G -->|"Private VPC"| D["Adoption Speed VM"]
    G -->|"Private VPC"| A["Austin VM"]
```

The development stack uses five internal IPs and permits TCP 8080 from the Gateway service account to the model VM service accounts. IAP provides authenticated access to the Gateway. All five VMs pull their own image from Artifact Registry. Each model VM reads only its own staged GCS prefix and verifies each SHA-256 digest before loading. Each VM writes its own container logs to Cloud Logging. Local Compose replaces VPC routes with service DNS and local read-only artifact mounts.

| Gateway route | Input | Output |
| --- | --- | --- |
| `POST /api/predict/breed` | Multipart `file`, JPEG/PNG | Model and dataset metadata, uncertainty assessment, top-three breeds |
| `POST /api/predict/pawpularity` | Multipart `file`, JPEG/PNG | Raw score, bounded display score, score meaning |
| `POST /api/predict/adoption-speed` | JSON `{"split":"validation","row":0}` | Existing prepared row index, slow-adoption probability, threshold, class |
| `POST /api/predict/austin` | [Austin intake JSON](../src/deploy/cloud-run/austin/sample_request.json) | 30-day adoption probability and median remaining stay or a lower bound |
| `GET /api/health` | — | Gateway liveness |
| `GET /api/ready` | — | Readiness by model, HTTP 503 if degraded |

Each model has `/health`, `/ready`, and `/predict`. PetFinder rows refer to saved preprocessing matrices. The Gateway accepts `train` and `validation`, and a compatible raw-profile API would require separate preprocessing work. Austin receives raw intake fields according to its existing schema.

The Gateway uses a pooled HTTP client, a two-second connect timeout, and a configurable total prediction deadline of 125 seconds by default. Connection and network failures return 503, deadline failures return 504, and invalid upstream responses return 502. Valid status codes from known client and bounded-capacity errors are preserved with stable public messages. Each model allows one in-flight inference and returns 429 when busy. Independent models run concurrently. A Gateway deadline ends the client's request while an already-running native inference can finish on its worker.

The Gateway generates `X-Request-ID`, forwards it to the worker, and returns it to the caller. JSON logs record request status, model load duration, and per-inference duration. They exclude filenames, request bodies, and internal upstream URLs.

## Project structure

| Path | Purpose |
| --- | --- |
| `src/distributed-inference/furcast_serving` | Gateway, model service factory, adapters, response schemas, checksum verification |
| `src/distributed-inference/Dockerfile` | Five independent serving targets and health checks |
| `src/distributed-inference/breed-runtime` | Locked CPU serving dependencies for Breed |
| `compose.inference.yaml` | Local service DNS, model mounts, and loopback Gateway |
| `src/distributed-inference/{stage_artifacts,smoke}.py` | Stage trusted artifacts and exercise all four real-model contracts |
| `infrastructure/gcp` | Stack, dependency lock, startup, release scripts, and offline topology test |
| `.github/workflows/distributed-inference.yml` | Lint, local TCP tests, MS3 regressions, Compose config, five Docker build and import checks |

## Local runbook

Use a credentialed machine with access to the project's DVC remotes and the Austin release. Run from the repository root. Download only the referenced serving releases, and use a fresh staging path if another release is already present.

```bash
gcloud auth application-default login
uvx --from 'dvc[gs]>=3.67.1,<4' dvc pull \
  results/breed_identification/experiments/product_v1.dvc \
  results/pawpularity/experiments/baseline_v1.dvc \
  results/petfinder_adoption/experiments/baseline_v1.dvc \
  results/petfinder_adoption/preprocessing.dvc \
  results/austin_los/product_v1.dvc \
  results/austin_los/austin_current_competing.dvc
austin_dir=$(mktemp -d)
for file in model.joblib preprocessor.joblib schema.json; do
  gcloud storage cp "gs://ac215-furcast/models/austin_los/lgbm/dgc7360k/$file" "$austin_dir/$file"
done
python src/distributed-inference/stage_artifacts.py --austin-lgbm-dir "$austin_dir"
```

For AMD64 Linux, build and run the services directly. Set `DOCKER_DEFAULT_PLATFORM=linux/amd64` before building on an ARM host with emulation enabled. Files need to be readable by container UID 65532. Only the Gateway is published on the host, on loopback port 8080 by default.

```bash
docker compose -f compose.inference.yaml up --build -d
docker compose -f compose.inference.yaml logs -f
curl -fsS http://127.0.0.1:8080/api/ready
uv sync --locked --project src/module-api
uv run --locked --project src/module-api python src/distributed-inference/smoke.py \
  http://127.0.0.1:8080 /absolute/path/to/pet.jpg
```

Open `http://127.0.0.1:8080/` for the Breed demo and `/docs` for the four prediction contracts. The smoke script records request IDs and client latency for real predictions. Match each ID to the `model_inference` and `http_request` log events. Read `model_loaded` for startup latency, and run `docker stats --no-stream` for container memory. For a failure drill, stop only `pawpularity`, check that it returns 503 while Breed succeeds, then start it again and wait for readiness. `docker compose -f compose.inference.yaml down` removes the running containers and leaves staged artifacts available on disk.

Run the artifact-free tests locally:

```bash
uv sync --locked --project src/module-api
PYTHONPATH=src/distributed-inference:src/distributed-inference/tests:src/module-api:src/model-deploy/austin_los \
  src/module-api/.venv/bin/python -m unittest discover -s src/distributed-inference/tests -v
PYTHONPATH=src/module-api src/module-api/.venv/bin/python -m unittest discover -s src/module-api/tests -v
uv sync --locked --project infrastructure/gcp
infrastructure/gcp/.venv/bin/python -m unittest discover -s infrastructure/gcp/tests -v
docker compose -f compose.inference.yaml config -q
```

## GCP deployment runbook

The `dev` template targets the existing `ac215-508611` project, `us-central1`, and `us-central1-a`. It manages development resources under `fc-inf-dev`. Set each stack's project, region, zone, subnet CIDR, boot image, disk sizes, machine types, and immutable image digests as needed. Use a separate stack and subnet CIDR for production. `enableNat` defaults to false. Container-Optimized OS already supplies Docker and the Artifact Registry credential helper. Private Google Access supports Google API access from VMs without external IPs. Enable optional NAT only when an approved runtime dependency needs general internet egress. [Private Google Access](https://docs.cloud.google.com/vpc/docs/private-google-access) · [Container-Optimized OS](https://docs.cloud.google.com/container-optimized-os/docs/how-to/run-container-instance)

### Before applying

1. Run the local real-model smoke. Identify the team-approved Pulumi state backend and deployment principal. Verify that Compute Engine, Artifact Registry, IAP, IAM, Cloud Logging, and Cloud Storage are available and that the artifact bucket uses uniform bucket-level access for conditional IAM. `gcloud storage buckets describe gs://ac215-furcast` is a read-only check.
2. Confirm the state backend and stack. Review costs before any artifact uploads, image pushes, or `pulumi up`. Publishing steps use the existing bucket and repository and may incur storage or transfer charges. Run them only after approval. Check subnet and resource-name availability in the chosen project and the daemon's `gcplogs` driver on the selected COS image.
3. For pilot budgeting at 730 hours/month in Iowa, four `e2-standard-2` VMs at about $0.067/hour and one `e2-small` at about $0.017/hour total about $208/month. The 145 GiB of balanced disks add about $15/month, for a **rough $223/month** before logging, Artifact Registry and GCS storage/operations, egress, optional NAT, and taxes. Review idle compute first for a short demo. [VM pricing](https://cloud.google.com/products/compute/pricing/general-purpose) · [Disk pricing](https://cloud.google.com/compute/disks-image-pricing)

After publishing approval, authenticate Docker to Artifact Registry using `gcloud` and use a unique release name:

```bash
release=furcast-dev-v1
registry=us-central1-docker.pkg.dev
gcloud auth configure-docker "$registry"
bash infrastructure/gcp/release-images.sh "$registry/ac215-508611/furcast215" \
  "$release" .furcast-serving/images.json
bash infrastructure/gcp/release-artifacts.sh .furcast-serving ac215-furcast "$release"

cd infrastructure/gcp
uv sync --locked
pulumi stack select dev
# Use pulumi stack init dev only when this is a new authorized stack.
pulumi config set artifactPrefix "distributed/$release"
pulumi config set images -- "$(cat ../../.furcast-serving/images.json)"
pulumi config set artifactHashes -- "$(cat ../../.furcast-serving/sha256.json)"
pulumi preview --stack dev --diff
```

Preview with the real release and authenticated GCP provider before applying. Expect an isolated VPC/subnet, five internal addresses, five VM/service account pairs, two ingress rules, and additive scoped IAM memberships. Shared Artifact Registry and GCS resources should appear only as IAM grant targets. Stop the rollout if preview shows a deletion or replacement of existing team resources.

After explicit infrastructure and IAM approval, run `pulumi up --stack dev` from `infrastructure/gcp`. Authorize demo users through the team's IAP policy scoped to the Gateway and destination port 8080. From the infrastructure folder, open a local tunnel:

```bash
gcloud compute start-iap-tunnel "$(pulumi stack output gatewayName --stack dev)" 8080 \
  --project ac215-508611 --zone "$(pulumi stack output zone --stack dev)" \
  --local-host-port=127.0.0.1:8080
```

Use the local smoke command through the tunnel. Confirm logs and readiness for all services and compare each model output to the corresponding baseline. In the approved development stack, stop the Pawpularity VM, verify its route returns 503 while Breed succeeds, and start it again. The server should become ready with the same image digest. For operator SSH diagnostics, the stack can optionally allow IAP TCP 22, subject to existing IAP and OS Login permissions. [IAP TCP forwarding](https://docs.cloud.google.com/iap/docs/using-tcp-forwarding)

For releases, preview the new digests and update the startup metadata after approval. A VM must run its startup script again to consume changed metadata. Restart each changed model VM individually, wait for its readiness, and update the Gateway last if required. Pulling the replacement image precedes stopping its current container. Rollback uses the previous immutable digests and artifact prefix followed by the same restart procedure.

### Cleanup

After separate cleanup approval, review `pulumi destroy --stack dev --preview-only --diff`, then run `pulumi destroy --stack dev` while the selected stack is `dev`. This removes the stack-managed VMs, disks, network, IP reservations, and its IAM memberships. Shared GCS and Artifact Registry are outside stack ownership. Delete only the uniquely named staged release objects and image versions after confirming other stacks do not reference them. Remove the empty Pulumi stack only when its state is no longer needed.
