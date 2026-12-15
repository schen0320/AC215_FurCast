# FurCast

FurCast helps animal shelter staff register animals at intake and see each animal's predicted adoption chances. Staff upload photos and intake details in a web app. Three models then suggest the species and breed, score each photo, and predict the 30-day adoption probability and the expected remaining stay.

**Live deployment:** https://furcast.dpdns.org (GKE Autopilot, project `ac215-508611`, region `us-central1`).

1. [Architecture](#1-architecture)
2. [Prerequisites and setup](#2-prerequisites-and-setup)
3. [Deployment](#3-deployment)
4. [Usage](#4-usage)
5. [Known issues and limitations](#5-known-issues-and-limitations)

---

## 1. Architecture

```text
Browser ──HTTPS──> GKE Gateway (Google-managed TLS, furcast.dpdns.org)
                     └──> frontend (React + nginx) ──/api/v1──> firebase-bff (FastAPI)
                                                                 ├──> Firebase Auth + Firestore (project furcast-3ccfe)
                                                                 ├──> Cloud Storage photos (gs://ac215-furcast/furcast/)
                                                                 └──> gateway ──> breed, pawpularity, austin
Model workers download pinned weights from gs://ac215-furcast/distributed/<release>/ at startup.
```

| Component | Source | Technology |
|---|---|---|
| Staff web app | [`src/frontend-app/my-app/`](src/frontend-app/my-app/) | React 19, TypeScript, Vite, Tailwind CSS; served by nginx |
| BFF API (34 operations under `/api/v1`) | [`src/firebase-bff/`](src/firebase-bff/) | FastAPI, Firebase Admin |
| Inference gateway and model workers | [`src/distributed-inference/`](src/distributed-inference/) | FastAPI, one container per model |
| Austin data, training and release workflow | [`src/ml-workflow/austin_los/`](src/ml-workflow/austin_los/) and the matching folders under `src/data-collector`, `src/data-processor`, `src/model-training`, `src/model-deploy` | Python 3.12, Cox model + LightGBM |
| Cloud infrastructure | [`infrastructure/gke/`](infrastructure/gke/) | Pulumi (Python) |
| Kubernetes manifests | [`deploy/k8s/`](deploy/k8s/) | Kustomize, Gateway API |
| Release and deploy scripts | [`scripts/gke/`](scripts/gke/) | Bash, Python |
| CI/CD | [`.github/workflows/`](.github/workflows/) | GitHub Actions, Workload Identity Federation |

| Model | Used for |
|---|---|
| `breed` | Species and breed suggestions from the cover photo |
| `pawpularity` | Photo score for each photo; the best photo is suggested as cover |
| `austin` | 30-day adoption probability and expected remaining stay, trained on Austin Animal Center open data |

---

## 2. Prerequisites and setup

### 2.1 Prerequisites

| Need | For |
|---|---|
| Docker (with Compose and Buildx) | Running the stack locally, building images |
| Google Cloud CLI, signed in with `gcloud auth application-default login` | Live mode locally (Firebase, Firestore, Cloud Storage, model weights) |
| A Google account with access to `ac215-508611` and `furcast-3ccfe` | Live mode. On `ac215-508611` the account needs `serviceusage.services.use` (included in Editor and Owner), which the BFF uses as its billing project. Ask a project owner. |
| Node.js (version in [`.nvmrc`](src/frontend-app/my-app/.nvmrc)) | Frontend development |
| Python 3.12 and [uv](https://docs.astral.sh/uv/) | Backend tests, Austin workflow, Pulumi program |
| `kubectl` and `gke-gcloud-auth-plugin` (`gcloud components install gke-gcloud-auth-plugin`) | Inspecting or deploying to GKE |
| Pulumi CLI | Changing cloud infrastructure only |

### 2.2 Run the full stack locally

From the repository root:

```sh
./furcast up
```

This builds and starts the frontend, the BFF, the gateway and the three model workers. The first run downloads the released model weights into `.furcast-serving/` and generates a local photo-link signing key in `.furcast-local.env`, so it takes several minutes. Later runs reuse both.

| Service | URL |
|---|---|
| Staff app | http://localhost:3000 |
| BFF API | http://localhost:9000/api/v1 (the browser reaches it through http://localhost:3000/api/v1) |
| Inference gateway | http://localhost:8080 (interactive docs at `/docs`) |

| Command | Action |
|---|---|
| `./furcast up` | Build and start; run again after code changes |
| `./furcast ps` | Container status; the models show `healthy` after about a minute |
| `./furcast logs` | Follow the logs |
| `./furcast down` | Stop and remove the containers (weights and key are kept) |

`make up`, `make ps`, `make logs` and `make down` do the same.

**Troubleshooting**

- **Port already in use:** set `FRONTEND_PORT=3001` or `BFF_PORT=9001`.
- **`/api/v1/auth/session` returns 503:** your account lacks access to `furcast-3ccfe`, or lacks `serviceusage.services.use` on `ac215-508611`. IAM changes can take a few minutes to apply.
- **Apple Silicon:** the model services run as `linux/amd64` under emulation and start more slowly.

### 2.3 Run without GCP access

- **Frontend only, with built-in seed data (mock mode):** `docker compose up --build frontend`, then open http://localhost:3001 and sign in with any email and password. Data resets on page reload.
- **Full stack with deterministic fixture models:** `bash tests/ms4/run_compose_test.sh` runs the staff intake workflow end to end in a browser. It uses port 3000, so run `./furcast down` first.

### 2.4 Frontend development

```sh
cd src/frontend-app/my-app
npm ci
npm run dev        # mock mode at http://localhost:5173
```

Settings are read at build time. Copy [`.env.example`](src/frontend-app/my-app/.env.example) to `.env.local` to change them:

| Variable | Default | Meaning |
|---|---|---|
| `VITE_USE_MOCK` | `true` in `npm run dev`, `false` in `npm run build` | Mock mode or live mode |
| `VITE_API_BASE_URL` | `/api/v1` | API prefix |
| `VITE_FIREBASE_API_KEY`, `_AUTH_DOMAIN`, `_PROJECT_ID`, `_APP_ID` | none | Firebase Web config for live mode (public by design) |

### 2.5 Tests

```sh
npm --prefix src/frontend-app/my-app run lint
npm --prefix src/frontend-app/my-app run typecheck
npm --prefix src/frontend-app/my-app test

uv sync --locked --project src/module-api --python 3.12
uv sync --locked --project src/firebase-bff --python 3.12
uv sync --locked --project src/model-training/austin_los --python 3.12 --group ci
bash scripts/run_ms4_backend_tests.sh          # backend suites + combined coverage (fails below 70%)

uv sync --locked --project infrastructure/gke --python 3.12
uv run --locked --project infrastructure/gke python -m unittest discover -s scripts/gke/tests -v
uv run --locked --project infrastructure/gke python -m unittest discover -s infrastructure/gke/tests -v
kubectl kustomize deploy/k8s/overlays/demo > /dev/null   # manifests render
```

The [testing guide](docs/ms4/testing.md) covers the browser and six-container system tests. [CI/CD pipeline](docs/ms5/ci-cd.md) lists which tests run for each component.

---

## 3. Deployment

### 3.1 What runs where

| Resource | Value |
|---|---|
| Cluster | `furcast-demo`, GKE Autopilot, `us-central1`, private nodes with Cloud NAT, Workload Identity enabled |
| Namespace | `furcast`: six Deployments (frontend, firebase-bff, gateway, breed, pawpularity, austin), one replica each, internal ClusterIP Services, NetworkPolicies |
| Public entry | Gateway API `furcast` + HTTPRoute, static IP `8.232.136.9`, Google-managed certificate `furcast-demo-tls`, HTTPS 443 only |
| DNS | Cloudflare A record `furcast.dpdns.org → 8.232.136.9`, **DNS only** (grey cloud) so Google can issue and renew the certificate |
| Images | Artifact Registry `us-central1-docker.pkg.dev/ac215-508611/furcast215`, deployed by digest |
| Model weights | `gs://ac215-furcast/distributed/<release>/`, pinned with SHA-256 in [`config/gke-model-release.json`](config/gke-model-release.json) (currently `2026-12-08-v1`) |
| Cloud identities | No service-account keys. Each workload has its own Google service account through Workload Identity: `fc-gke-demo-firebase-bff` (Firestore, Firebase Auth, `furcast/` photos), `fc-gke-demo-{breed,pawpularity,austin}` (read only their own model folder), `fc-gke-demo-nodes` (node runtime, image pull). GitHub Actions uses `furcast-github-deploy` through Workload Identity Federation. |
| Pulumi state | `gs://ac215-508611-pulumi-state`, stack `furcast-gke/demo` (passphrase-encrypted) |

### 3.2 One-time infrastructure (already applied)

The Pulumi program in [`infrastructure/gke/__main__.py`](infrastructure/gke/__main__.py) creates the network, NAT, cluster, service accounts and their IAM bindings, static IP and certificate. It reuses the existing bucket and Artifact Registry repository and refuses any stack other than `demo / ac215-508611 / us-central1`. Run it only to change infrastructure:

```sh
cd infrastructure/gke
uv sync --locked --python 3.12
pulumi login gs://ac215-508611-pulumi-state
export PULUMI_CONFIG_PASSPHRASE=...        # ask the stack owner
pulumi stack select demo
pulumi preview --diff                      # review every IAM change
pulumi up
```

The running account needs to create clusters, networks, load-balancer resources and service accounts, and to change IAM on `ac215-508611`, `furcast-3ccfe`, the `furcast215` repository and the `ac215-furcast` bucket.

An administrator then bootstraps the namespace once. The CI/CD identity is not allowed to do this:

```sh
gcloud container clusters get-credentials furcast-demo --region us-central1 --project ac215-508611
CTX=gke_ac215-508611_us-central1_furcast-demo
kubectl --context=$CTX apply -f deploy/k8s/base/namespace.yaml
kubectl --context=$CTX -n furcast create secret generic furcast-media \
  --from-file=signing-key=/path/to/protected/signing-key          # >= 32 characters, never in Git
# bootstrap-rbac.yaml with the deploy service account substituted for the placeholder
kubectl --context=$CTX apply -f deploy/k8s/bootstrap-rbac.yaml
```

After `pulumi up`, point DNS at the reserved IP (`pulumi stack output publicIp`): in Cloudflare, add an `A` record for `@` with that IPv4 address, proxy status **DNS only**, TTL Auto. Do not add an AAAA record. The Google-managed certificate becomes `ACTIVE` once the record resolves and the Gateway references it; check with `gcloud compute ssl-certificates describe furcast-demo-tls --global --project ac215-508611`. Network ranges and other stack settings are in [`Pulumi.demo.yaml`](infrastructure/gke/Pulumi.demo.yaml).

### 3.3 Automatic deployment (CI/CD)

| Workflow | Trigger | What it does |
|---|---|---|
| [`m5-ci.yml`](.github/workflows/m5-ci.yml) — **M5 CI** | Every pull request; pushes to any branch except `main` (on `main`, the release workflow runs it) | Frontend, BFF, gateway, model worker, data and training suites; six-container browser test; combined backend coverage ≥ 70%. **M5 CI Gate** is the required check on `main`. |
| [`m5-gke-checks.yml`](.github/workflows/m5-gke-checks.yml) | Pull requests and pushes | Offline GKE release and Pulumi topology tests; no cloud credentials |
| [`m5-deploy.yml`](.github/workflows/m5-deploy.yml) — **M5 GKE application release** | Push to `main` (a merged pull request) | Runs M5 CI on the pushed commit. If it passes and `ENABLE_GKE_DEPLOY=true`, it signs in through Workload Identity Federation, verifies the model hashes, builds and pushes six `linux/amd64` images, renders the manifests with image digests, applies them with a server-side dry run first, waits for all six rollouts and the Gateway, then checks public health (HTTP 200 and `status=ok`, up to 12 attempts 5 s apart). If a rollout or the health check fails, [`rollout.py`](scripts/gke/rollout.py) restores the previous objects and the run fails. It rejects a commit that is no longer the branch tip. |
| [`austin-ml.yml`](.github/workflows/austin-ml.yml) — **Austin ML workflow** | Daily at 11:17 UTC; pushes to Austin pipeline paths on `main`, `milestone5`, `ms5-test`; manual | Collect → process → train → evaluate the Austin models. Scheduled and push runs use `historical-replay`, which never deploys. See [4.3](#43-austin-retraining-workflow). |

Each release uploads an artifact `gke-release-<sha>` with the image digests, rendered manifests, rollout log, public health log and the URL of the CI run. The first automatic release succeeded on 2026-12-12 from `milestone5` ([run 49011516784](https://github.com/schen0320/AC215_FurCast/actions/runs/49011516784)), before the trigger moved to `main`. Automatic main delivery passed in [run 49156589405](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589405); current results and recovery evidence are indexed in [M5 CI/CD evidence](docs/evidence/ms5/ci/README.md).

Required GitHub settings (repository administrator):

| Scope | Name | Value |
|---|---|---|
| Repository variable | `ENABLE_GKE_DEPLOY` | `true` |
| Environment `gke-demo` | `GKE_WIF_PROVIDER` | `projects/62288061054/locations/global/workloadIdentityPools/furcast-github/providers/github-main` |
| Environment `gke-demo` | `GKE_DEPLOY_SERVICE_ACCOUNT` | `furcast-github-deploy@ac215-508611.iam.gserviceaccount.com` |
| Environment `gke-demo` | `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_APP_ID` | Public Firebase Web config of `furcast-3ccfe` |

The deploy identity can push images to `furcast215`, view the cluster, read `gs://ac215-furcast/distributed/`, and update application objects in namespace `furcast`. It cannot change RBAC, write Secrets, delete resources or change IAM. See [docs/M5_CD_SETUP.md](docs/M5_CD_SETUP.md).

### 3.4 Manual release

Use this when CI/CD is unavailable. Run from the repository root on a clean checkout of a commit that passed CI, with the cluster credentials from 3.2.

```sh
GIT_SHA="$(git rev-parse HEAD)"
gcloud auth configure-docker us-central1-docker.pkg.dev
uv sync --locked --project infrastructure/gke --python 3.12
export VITE_FIREBASE_API_KEY=... VITE_FIREBASE_APP_ID=...
export FURCAST_APPROVE_PUBLISH=furcast-demo FURCAST_APPROVE_DEPLOY=furcast-demo
export FURCAST_DEPLOY_PYTHON="$PWD/infrastructure/gke/.venv/bin/python"
mkdir -p build/gke
bash scripts/gke/release-images.sh "$GIT_SHA" config/gke-model-release.json build/gke/release.json
python3 scripts/gke/render_release.py build/gke/release.json build/gke/rendered
bash scripts/gke/deploy.sh build/gke/rendered     # applies, waits for rollouts, runs verify.sh, restores on failure
```

The `FURCAST_APPROVE_*` variables are guards against accidental runs. `release-images.sh` refuses to overwrite an existing release manifest, so each release directory stays available for rollback.

### 3.5 Publishing new model weights

1. Upload the files to a **new** prefix such as `gs://ac215-furcast/distributed/2027-03-15-v2/<model>/`. Never overwrite a released prefix.
2. Update `artifact_prefix` and every SHA-256 in [`config/gke-model-release.json`](config/gke-model-release.json) (schema: [`config/gke-model-release.example.json`](config/gke-model-release.example.json)).
3. Merge through a pull request. The next release downloads every file and aborts if a hash does not match.

### 3.6 Scaling, monitoring and rollback

On December 15, 2026, the live `firebase-bff` Deployment was scaled from one replica to two and back to one; the public API returned HTTP 200 at every step. [Screenshots and command logs](docs/evidence/ms5/kubernetes/README.md#manual-kubernetes-scaling) · [Reproduction steps](docs/evidence/ms5/kubernetes/scaling/README.md)

```sh
CTX=gke_ac215-508611_us-central1_furcast-demo
kubectl --context=$CTX -n furcast get deployments,pods,gateway,httproute
kubectl --context=$CTX -n furcast scale deployment/firebase-bff --replicas=2
kubectl --context=$CTX -n furcast rollout status deployment/firebase-bff
kubectl --context=$CTX -n furcast scale deployment/firebase-bff --replicas=1
kubectl --context=$CTX -n furcast logs deploy/firebase-bff
```

All BFF replicas share the `furcast-media` Secret, so photo links stay valid across replicas. Cloud Logging can be filtered by cluster `furcast-demo` and namespace `furcast`. Model workers report ready on `/ready` only after their weights load; liveness uses `/health`.

`deploy.sh` saves the current objects before applying a release and restores them automatically if a rollout or the public health check fails ([evidence of a real restore](docs/evidence/ms5/ci/README.md#recovery-history)). To return to an older release by hand, re-run `deploy.sh` on that release's `rendered/` folder from its `gke-release-<sha>` artifact. `kubectl rollout undo` alone does not keep the six services and the model release consistent.

### 3.7 Cost and clean-up

Estimated with on-demand `us-central1` prices on 2026-12-08, before credits. The six Pods request 4 vCPU, 10 GiB memory and 10 GiB ephemeral storage in total.

| Item | USD per day |
|---|---:|
| Autopilot CPU (4 vCPU) | 4.27 |
| Autopilot memory (10 GiB) | 1.18 |
| Ephemeral storage (10 GiB) | 0.03 |
| Cluster management fee | 2.40 |
| Global forwarding rule | 0.60 |
| Cloud NAT (excluding traffic) | 0.19–0.25 |
| **Fixed total** | **about 8.7** |

Plan on USD 10–15 per day for a low-traffic demo. Storage, logging and network traffic are billed by usage. A second BFF replica adds about USD 0.03 per hour. Sources: [GKE pricing](https://cloud.google.com/kubernetes-engine/pricing), [network pricing](https://cloud.google.com/vpc/network-pricing).

Scaling Pods to zero does not stop cluster, load-balancer or NAT charges. To remove the demo, in this order:

1. Set repository variable `ENABLE_GKE_DEPLOY` to `false`, and keep the last successful `gke-release-<sha>` artifact.
2. Delete the HTTPRoute and Gateway in namespace `furcast`, then confirm in Google Cloud that the load balancer and its network endpoint groups are gone.
3. Set `furcast-gke:deletionProtection` to `"false"` in `Pulumi.demo.yaml`, run `pulumi up`, then `pulumi destroy` after checking that the plan touches only this stack.
4. Delete the Cloudflare `A` record.
5. Delete the GitHub deploy identity (WIF providers, `furcast-github-deploy`), which Pulumi does not manage.

Keep the shared bucket `ac215-furcast`, the `furcast215` repository and the Firebase project. Do not delete the whole GCP project. Afterwards, check GKE, forwarding rules, static IPs, NAT and Billing.

---

## 4. Usage

### 4.1 Staff web app

Open https://furcast.dpdns.org, or http://localhost:3000 locally.

| Page | What staff do |
|---|---|
| `/register`, `/login`, `/invite` | Sign up with email and password or Google, verify the email, create an organization; the owner invites staff from `/workspace` |
| `/dashboard` | See animals in care with the 30-day adoption probability and expected remaining stay. Search, filter and sort; open an animal to see photos, scores and suggestions; put an animal on hold; record its outcome (adopted, transferred, returned to owner, died, euthanized, other) |
| `/intake/new` | Register an animal in five steps (below); **Save Draft** keeps progress |
| `/animals/:id/edit` | Edit a saved animal with the same five steps |
| `/monitoring` | See how many predictions are current, how today's predictions are distributed, a plain-language description of each model, and how often staff changed model suggestions |
| `/shelter`, `/workspace` | Shelter profile; invite and remove staff |

Intake steps:

1. **Upload Photos:** up to five JPEG or PNG photos, 8 MB each. Each photo gets a score and the best is marked **Suggested cover**. The breed model runs on the cover.
2. **Basic Info:** species and breed are prefilled from the breed model's top candidates; confirm or change them, then add age, coat color and mixed breed.
3. **Profile Details:** name, intake date, sex, intake type and condition, spay/neuter and vaccination status, compatibility with kids, dogs and cats, notes.
4. **Description Draft:** review, edit or regenerate an adoption description drafted from the confirmed fields (Vertex AI when enabled, labeled templates otherwise).
5. **Review & Publish:** **Publish** creates the animal, computes its predictions and adds it to the dashboard.

Every value from a model, a rule or a template carries a source badge, so staff can tell predictions from their own entries. When a model fails, that value shows `model_error` and the rest of the page still works.

### 4.2 API

```sh
curl https://furcast.dpdns.org/api/v1/health        # {"status":"ok",...}; no token needed
curl http://localhost:8080/api/ready                # local gateway: {"status":"ready","models":{...}}
```

Other BFF endpoints need a Firebase ID token for a signed-in, email-verified staff account; without one they return `401`. To call them by hand, sign in to the app, copy the `Authorization: Bearer …` header from any `/api/v1` request in the browser's developer tools, and send it:

```sh
TOKEN=...   # the part after "Bearer "
curl -H "Authorization: Bearer $TOKEN" https://furcast.dpdns.org/api/v1/auth/session
curl -H "Authorization: Bearer $TOKEN" "https://furcast.dpdns.org/api/v1/animals?sort=pAdoptNext30&order=desc&pageSize=5"
```

Every model value carries a `sourceInfo` object with the model name, training population and computation time. References: [API contract](docs/ms4/backend_api_contract.md), [OpenAPI specification](docs/ms4/openapi.yaml), [serving and artifact versions](docs/distributed-inference.md).

### 4.3 Austin retraining workflow

The workflow collects four Austin open-data tables, checks data quality, freezes a monthly evaluation cohort, retrains both models from scratch, compares them with the current model on the same animals, and packages a release only if the new model is better. Metrics, promotion thresholds and real-data results: [docs/M5_ML_METRICS.md](docs/M5_ML_METRICS.md). Workflow details: [src/ml-workflow/austin_los/README.md](src/ml-workflow/austin_los/README.md).

Run it locally from the repository root:

```sh
uv sync --locked --project src/model-training/austin_los --python 3.12
# Fictional fixture data; repeatable, never promotes a model
uv run --locked --project src/model-training/austin_los python src/ml-workflow/austin_los/run_ms5.py \
  --mode simulated --workdir outputs/austin-ms5
# Real data, promotion check (see 5. for why this currently stops with "blocked")
uv run --locked --project src/model-training/austin_los python src/ml-workflow/austin_los/run_ms5.py \
  --mode real --workdir outputs/austin-ms5
```

On GitHub: **Actions → Austin ML workflow → Run workflow**. Choose `mode` (`simulated` or `real`) and `evaluation_purpose` (`promotion` or `historical-replay`). `historical-replay` runs the full pipeline on past real data and compares old and new models, but never deploys. Scheduled and push runs use `historical-replay`, in `real` mode on `main` and `simulated` mode on other branches; a manual run defaults to `real` + `historical-replay`. Each run writes its decision to the job summary and uploads `austin-ms5-<run_id>`; open `run.json` for `status` and `reason`. `blocked` and `rejected` are expected decisions and do not fail the job; only execution errors do.

| `status` | Meaning |
|---|---|
| `skipped_no_meaningful_change` | Same data and code as the last completed run; nothing retrained |
| `blocked` | Not enough data to evaluate fairly (see `reason`); current model kept |
| `rejected` | Candidate trained and evaluated but did not beat the current model |
| `eligible` | Candidate passed the gate; a release was packaged |
| `simulated_completed`, `historical_replay_completed` | Demonstration runs; never promoted |

---

## 5. Known issues and limitations

**Deployment and CI/CD**

- **Every merge into `main` redeploys all six services**, including documentation-only changes, unless the merge commit message contains `[skip ci]`. The release rebuilds the images; the running application is unchanged if the code is.
- **Pushes to `adoption_prediction` can also deploy** to the same cluster through the `github-adoption` provider. It exists for testing the retraining release path and should be removed when that testing ends.
- **Single replica, no autoscaling.** Each service runs one Pod; a Pod restart briefly interrupts that service. Scaling is manual (3.6).
- **HTTPS only.** There is no HTTP-to-HTTPS redirect. The Cloudflare record must stay DNS only, or certificate renewal fails.
- **Public health check is read-only.** `verify.sh` checks `/api/v1/health`; it does not sign in, write data or call the models. Real sign-in, photo upload, persistence and model output must be checked by hand in a test workspace.
- **Cost.** The demo cluster costs roughly USD 9–15 per day while running, even when idle; scaling Pods to zero does not stop cluster, load-balancer and NAT charges. See [3.7](#37-cost-and-clean-up) for the estimate and clean-up order.

**Models and retraining**

- **Real Austin promotion is blocked until about 2027-03-01.** A fair comparison needs animals that entered the shelter after 2026-10-12 (unseen by the current model) and were then observed for 90 days. The first such month is November 2026, observable from 2027-03-01. Until then, a manual real `promotion` run returns `blocked` with `insufficient_evaluation_support: no mature independent promotion window`. Scheduled runs use `historical-replay` instead, which trains on real data but cannot deploy. See [docs/M5_ML_METRICS.md](docs/M5_ML_METRICS.md).
- **Automatic Austin model rollout to GKE is off.** It needs `ENABLE_AUSTIN_GKE_DEPLOY`, a Workload Identity provider that trusts `austin-ml.yml`, and durable workflow state in Cloud Storage (`AUSTIN_MS5_GCS_PREFIX`); none are configured. New Austin weights reach GKE through 3.5.
- **Only the Austin model has a quality gate.** Breed and Pawpularity releases are checked for file integrity (SHA-256) only, not for accuracy. See [docs/M5_ML_METRICS.md](docs/M5_ML_METRICS.md).
- **Austin data caveats.** Censoring for animals with no recorded outcome uses an inherited heuristic, and animal identity across the legacy and current data sources is only partly matched.

**Testing**

- **Combined backend coverage is 71.95%** (minimum 70%) across the configured backend and API files; individual modules may be lower. The [measured gap list](docs/ms5/test-gaps.md) names every partly covered or untested function.
- **Fixture tests do not prove cloud behavior.** The six-container browser test uses fixture identity, in-memory storage and deterministic models. Real Firestore transactions, Cloud Storage and IAM failures, Firebase sign-in and loading released weights are not covered by CI.

**Local environment**

- Apple Silicon runs the model containers under `linux/amd64` emulation, which is slow.
- Running LightGBM on macOS requires `libomp` (`brew install libomp`).

---

**More documentation:** [model metrics and thresholds](docs/M5_ML_METRICS.md) · [CI/CD pipeline](docs/ms5/ci-cd.md) · [CD setup](docs/M5_CD_SETUP.md) · [deployment evidence](docs/evidence/ms5/kubernetes/README.md) · [Austin workflow evidence](docs/evidence/ms5/austin/README.md) · [application design](APPLICATION_DESIGN.md) · [testing guide](docs/ms4/testing.md)
