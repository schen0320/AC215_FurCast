# FurCast GKE deployment preflight

On December 8, 2026, the local terminal authenticated to Google Cloud and confirmed the shared backing services. After the initial GKE API error, the user approved API enablement and publication to an independent GitHub branch. Deployment, live acceptance, scaling and cleanup are pending approval and execution.

## Approved GKE API enablement and GitHub push

- At 06:28 UTC, `gcloud services enable container.googleapis.com --project=ac215-508611` succeeded. Service Usage listed the GKE API as enabled. The post-enable project cluster list returned `[]` and the `us-central1` description of `furcast-demo` returned HTTP 404. There was no cluster to connect to or reuse. [Enablement and inventory transcript](2026-12-08-gke-api-enable.txt)
- The post-enable service inventory also included `autoscaling.googleapis.com`, `containerfilesystem.googleapis.com`, `dns.googleapis.com`, `file.googleapis.com` and `gkebackup.googleapis.com`, which were absent from the earlier snapshot. The recorded enable command targeted only `container.googleapis.com`. Google documents automatic enablement of Backup for GKE. [Backup for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/how-to/install)
- The independent branch `m5-gke-integration-local` ran both offline workflows at `89c48cd7ca36478f2dc0e2fe90bc25eb95f8b66e`. GKE offline checks and all 15 full M4 CI jobs passed. GitHub reported 78% backend line coverage (2,147 statements, 466 missed), and the corrected browser outcome test passed. [Branch](https://github.com/schen0320/AC215_FurCast/tree/m5-gke-integration-local) · [GKE offline checks](https://github.com/schen0320/AC215_FurCast/actions/runs/48002456611) · [M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/48002456585)

## Cloud inventory before API enablement

| Check | Result |
|---|---|
| `gcloud auth list --filter=status:ACTIVE --format='value(account)' --project=ac215-508611` | One active local Google identity, redacted in the saved log. |
| `gcloud container clusters list --project=ac215-508611` | Exit 1. HTTP 403 with the message that the Kubernetes Engine API was unused or disabled. The project's enabled API list omitted `container.googleapis.com`. |
| `gcloud artifacts repositories describe furcast215 --project=ac215-508611 --location=us-central1` | Exit 0. Standard Docker repository, Google-managed encryption, 3,963.271 MB currently stored. Package listings show six Austin-related packages. The planned GKE package names `frontend`, `firebase-bff`, `gateway`, `breed`, `pawpularity` and `austin` were absent from that list. Tag queries for the verification SHA returned `NOT_FOUND`. |
| `gcloud storage buckets describe gs://ac215-furcast --project=ac215-508611` | Bucket exists in the US multi-region with uniform bucket-level access. |
| `gcloud storage ls --recursive gs://ac215-furcast/distributed/ --project=ac215-508611` | CLI returned `One or more URLs matched no objects`. The Cloud Storage JSON API returned HTTP 200 with zero visible objects and no next page for `prefix=distributed/`. |
| `gcloud billing projects describe ac215-508611 --project=ac215-508611` | Billing enabled. Available credits and attributable usage charges are unknown. |
| Compute inventory and quotas | `us-central1` CPU quota 200, usage 5. Regional in-use IP quota 8, usage 1. Global external managed forwarding rule quota 15, usage 0. The visible subnets are auto-mode default subnets and do not overlap the planned ranges `10.86.0.0/20`, `10.88.0.0/16` and `10.87.0.0/20`. Compute and IAM listings returned no matches for the planned VPC, named global IP, certificate or `fc-gke-demo-*` accounts. GKE-specific quotas and capacity remain unverified. |
| Firebase and Firestore | Management API, with `furcast-3ccfe` as the quota project, returned one Web App. Its `apiKey`, `appId`, `authDomain` and `projectId` are present. Identity Toolkit returned HTTP 200 and confirmed the demo domain is authorized. The default Firestore database exists in `nam5` in Native mode. Values and user records were omitted. |
| APIs and permission checks | Compute, Artifact Registry, IAM, IAM Credentials, Logging, Monitoring and Storage are enabled in `ac215-508611`. STS was absent from the enabled list. A Cloud Resource Manager `testIamPermissions` request returned 403 `SERVICE_DISABLED` for `cloudresourcemanager.googleapis.com` on the quota project. Whether the operator has `serviceusage.services.enable` remains unverified. |
| Pulumi and Kubernetes | The repository has `infrastructure/gke/Pulumi.demo.yaml`. The local terminal has no Pulumi CLI on PATH or configured backend detected. The `demo` state and actual preview are pending backend identification and access. The GKE auth plugin was absent from PATH. The live namespace, Services, EndpointSlices, image digests, Workload Identity bindings, Kubernetes ServiceAccounts, `furcast-media` / `signing-key`, HPA and rollout state could not be queried. |
| Public endpoint | A and AAAA DNS queries returned NOERROR with zero answers. `curl https://furcast.dpdns.org/api/v1/health` returned exit 6, `Could not resolve host`. There is no verified application URL. |

[Redacted terminal output](2026-12-08-cloud-preflight.txt)

## Git and release inputs

The original checkout was clean on `ms4-workspace-onboarding` at `84d1d9766ccd2dbc302738d24cb4cf233b108eeb`. The initial `git fetch origin` was blocked by read-only `.git` metadata. The authorized retry succeeded. The origin spelling and supplied GitHub URL resolve to the same requested heads.

| Fetched ref | SHA / result |
|---|---|
| `m5-gke-deployment` | `50c3b0da8cdb7fdef4379b6205b72a5f37c7ecfc`. The original work branch is its ancestor, 74 commits behind. [GKE checks](https://github.com/schen0320/AC215_FurCast/actions/runs/47972769959) · [M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/47972769657) |
| `m5-gke-verification` | `988b039ab80b64307102fcd74ad00a4c69112430`. One commit ahead of deployment, including the nine-object SHA-256 gate. [GKE checks](https://github.com/schen0320/AC215_FurCast/actions/runs/47998292585) · [Full M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/47998292643) |
| `milestone5` and `milestone4` | Both point to `a706904c09c69a45a2e3e0a6e333e28326e862de`. Relative to deployment, there are six commits on the GKE side and 18 on the milestone side. One CI run passed. The other failed at the outcome browser test. [Passing M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/47985229513) · [Failing browser job](https://github.com/schen0320/AC215_FurCast/actions/runs/47985302028/job/147204242593) |

Branch `m5-gke-integration-local` merges both lines at `baefca6a1aeef94c2447c0f2caed2c0f892bcc81`. The failed browser assertion reproduced locally. The panel is designed to close when an outcome is recorded. The corrected fixture checks that the panel closes and validates the saved outcome after opening the animal from Past animals. The candidate also makes the GCS project and deploy-script Kubernetes context and namespace explicit. The locally tested code commit is `65266009879cba9f93805c58406d64f01e363b9c`.

The six `linux/amd64` builds use `src/frontend-app/my-app/Dockerfile` (React build and nginx runtime), `src/firebase-bff/Dockerfile` (FastAPI BFF) and `src/distributed-inference/Dockerfile` (the `gateway`, `breed`, `pawpularity` and `austin` targets). The planned frontend API base is `/api/v1`. The BFF calls the gateway over Kubernetes Service DNS, and the gateway routes to the three workers. The Docker client is installed, and the daemon was unavailable when checked. Final image digests and new image sizes are pending the approved build.

The repository's `MODEL_FILES` requires the following objects within one immutable `distributed/<release>` prefix. Git contains only the example release manifest with zero hashes. The team's approved prefix and trusted SHA-256 manifest are required to verify these bytes and publish.

| Model | Objects |
|---|---|
| Breed | `best_model.pth` |
| Pawpularity | `encoder.pt`, `head.npz`, `metrics.json` |
| Austin | `M1.joblib`, `train_fitted_preprocessor.joblib`, `lgbm/model.joblib`, `lgbm/preprocessor.joblib`, `lgbm/schema.json` |

## Offline validation and local fixtures

| Command | Result |
|---|---|
| `uv sync --locked --project infrastructure/gke --python 3.12` and the same for `src/module-api`, `src/model-training/austin_los` and `src/firebase-bff` | Locked Python environments installed. The frontend browser run also used the module API's `browser` dependency group and Playwright Chromium. |
| `python -m unittest discover -s infrastructure/gke/tests -v` and `python -m unittest discover -s scripts/gke/tests -v` in the GKE environment | 1 Pulumi topology mock and 6 release tests passed. Tests exercise positive and negative fixture digests, all nine object reads and offline render checks. |
| `bash -n` for `scripts/gke/*.sh` and `scripts/ci/*.sh` and `kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast kustomize <path>` | Shell syntax passed. The base and demo overlay rendered offline at 852 and 922 lines. Kubernetes server-side admission is pending. |
| `PYTHONPATH=scripts/ci python3 -m unittest discover -s scripts/ci/tests -v` and `python3 -m unittest discover -s ops/monitoring -p 'test_*.py' -v` | 16 CI policy and 10 monitoring tests passed on the integrated candidate. |
| `bash scripts/run_ms4_backend_tests.sh` | At `988b039`, 10 distributed, 18 API, 17 Austin and 27 BFF tests passed, with 76% combined line coverage (1,950 statements, 466 missed). At `6526600`, 10 distributed, 18 API, 17 Austin and 38 BFF tests passed, with 78% combined line coverage (2,147 statements, 466 missed). The suites use test clients, fixtures and local TCP servers. |
| `bash scripts/ci/frontend.sh` with Node 24.12.0 | ESLint, 12 Node tests, the Vite build and 5 local Playwright/MSW tests passed on `6526600`. The outcome case failed before the assertion fix. |
| `VITE_USE_MOCK=false VITE_API_BASE_URL=/api/v1 npm run build --prefix src/frontend-app/my-app` with placeholder Firebase settings | The production-mode frontend build passed locally. |
| Repository M4 Ruff serving-code scope, plus the changed model verifier and browser test | Passed. A separate optional check of the entire `scripts/gke` directory flagged pre-existing multi-statement lines in the release tests outside the M4 lint scope. |
| `uvx --from pre-commit==4.3.0 pre-commit run --all-files --show-diff-on-failure` | All nine configured hooks passed. |

[GKE and CI-policy output](2026-12-08-offline-gke.txt) · [Backend fixture and coverage output](2026-12-08-backend-fixture.txt) · [Frontend fixture output](2026-12-08-frontend-fixture.txt) · [Local MSW screenshot of the reopened outcome](2026-12-08-frontend-fixture.png)

## Approval plan

The API approval and branch publication are complete. The new inventory found no cluster. The next infrastructure approval depends on identifying the Pulumi backend and reviewing the `demo` preview. The proposed deployment reuses the existing Registry, GCS bucket and Firebase project.

The infrastructure plan requires the team-approved Pulumi backend and `demo` stack. Preview creation, updates, replacements and deletions are unknown. For an empty stack, static code declares one VPC, one subnet, one router, one Cloud NAT, one regional Autopilot cluster, five Google service accounts, 14 IAM membership resources, one global static IP and one managed certificate. The configuration calls for private nodes, a public control-plane endpoint, the standard Gateway API channel and pool `ac215-508611.svc.id.goog`. Inventory and preview determine the actual operations. Confirm other API requirements before any further activation. Investigate unexpected deletes or replacements and obtain separate approval for stack initialization, imports or adoption of existing resources.

| Operation | Scope requiring approval |
|---|---|
| Infrastructure and IAM | Approve the actual preview before creation or change. Node identity gets the GKE default node role and Registry reader. Four Kubernetes identities receive `iam.workloadIdentityUser` bindings to their Google service accounts. Three model workers receive conditional objectViewer on their model-specific `distributed/` paths. BFF receives datastore.user, firebaseauth.viewer and quota-consumer in `furcast-3ccfe`, quota-consumer in `ac215-508611` and conditional objectUser under the bucket's `furcast/` photo path. |
| Model staging | Requires separate approval if the team has yet to stage the models. Upload only team-approved objects to a new immutable prefix with an approved digest manifest. |
| Image publish | Verify all nine real GCS bytes before publication. Publish six amd64 images to the existing Registry and record SHA, digest, model release ID and UTC time. Image storage and transfer usage will be based on the measured compressed bytes. |
| Application deploy | Reuse a verified deployment when suitable. If needed and approved, create the `furcast` namespace and `furcast-media` Secret. Run server-side dry run first, then wait for six ready Deployments and verify Service endpoints. |
| Public HTTPS and DNS | Approve the external HTTPS Gateway, Route, static IP and Google-managed certificate. Point the DNS-only A record at the verified IP and check Gateway/Route conditions and TLS. |
| Live test writes | Approve a staff test account, one synthetic intake and one photo. Test real login, outputs from three workers, Firestore/GCS persistence after refresh, and unauthenticated rejection. |
| Manual scaling | From a healthy single BFF replica with no HPA or active deployment controlling the count, approve `1 → 2 → 1`. Save three UTC snapshots, exercise the same saved intake while two replicas are up and confirm the removed Pod exits. Restore the single-replica baseline if a smoke check fails. |
| Cleanup | Approve only the demo records and resources created for this deployment, following a reviewed cleanup plan. Shared resources and any pre-existing cluster remain outside that scope. |
| GitHub delivery | Authorized and pushed to the independent branch. A merge, auto-publish enablement or CI deploy identity needs its own approval. |

At the declared requests of 4 vCPU, 10 GiB RAM and 10 GiB ephemeral storage, the on-demand Pod total is about $0.229/hour before Autopilot admission changes. The $0.10/hour management fee before credits, $0.025/hour global forwarding rule fee and $0.0078–0.0106/hour NAT assumption (2–4 nodes, one IP) bring the standing estimate to $0.361–0.364/hour or $8.67–8.74/day. An unused reserved IP may add $0.01/hour while it is unattached. A second BFF replica adds about $0.0273/hour. An assumed four-hour demonstration including teardown is about $1.45–1.46 fixed, or $1.67–2.50 using the low-traffic planning rate of $10–15/day. Storage, transfer, requests and logging vary with actual usage. [GKE pricing](https://cloud.google.com/kubernetes-engine/pricing) · [Load balancing pricing](https://cloud.google.com/load-balancing/pricing) · [NAT and IP pricing](https://cloud.google.com/vpc/network-pricing) · [Registry pricing](https://cloud.google.com/artifact-registry/pricing)

No live Kubernetes log or screenshot was available. The captured browser screenshot comes from the local MSW fixture.

## TA script

“I integrated FurCast’s React frontend and Firebase backend with the inference gateway and its three model workers for a six-service GKE release. I added SHA-256 verification for the nine model files before image publishing and tested the Kubernetes manifests, API contracts, and staff workflows locally. The integrated backend reached 78 percent combined line coverage. With approval, I enabled the GKE API and confirmed the project has no cluster. The model release prefix is empty, so deployment, authenticated intake verification, and the one-to-two-to-one backend scaling demo are pending.”
