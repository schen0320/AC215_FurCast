# Milestone 5 Kubernetes audit

## Manual scaling screenshots

On December 15, 2026, a terminal walkthrough captured the live `firebase-bff` Deployment scaling from one replica to two and back to one.

| Stage | Observed at (UTC) | What the screenshot shows |
|---|---|---|
| [Baseline](scaling/baseline.png) | 20:04:12 | One desired and one Ready replica. The crop ends above the Pod and health output. |
| [Scale up](scaling/scale-up.png) | 20:05:03 | Two desired and two Ready replicas, both Pods Running, and HTTP 200 with `status: ok`. |
| [Scale down](scaling/scale-down.png) | 20:05:34 | One desired and one Ready replica, the extra Pod still Terminating, and HTTP 200 with `status: ok`. |

The command transcripts in [PR #33](https://github.com/schen0320/AC215_FurCast/pull/33) capture the earlier run, including baseline HTTP 200 and a final Kubernetes read-back after the extra Pod disappeared.

The [application deployment and read-only smoke test](2026-12-08-gke-app-deployment.md) records six ready services, the programmed Gateway, and the remaining public DNS and TLS checks.

The [infrastructure apply and GCP readback](2026-12-08-gke-infrastructure.md) records the running Autopilot cluster, IAM grants, static IP and certificate status.

The [release verification and shared backend preview](2026-12-08-gke-preview.md) records nine verified model objects, the initialized demo stack, the actual preview and the operator IAM permission gaps.

The [December 8 preflight](2026-12-08-preflight.md) records GKE API enablement, the empty cluster inventory, release blockers, integration CI and the approval plan.

## Manual Kubernetes Scaling Demonstration

On December 15, 2026, the live `firebase-bff` Deployment on `furcast-demo` in namespace `furcast` scaled from one replica to two and back to one. All six Deployments stayed Ready in the three snapshots.

| Stage | Desired Replicas | Ready Replicas | Result |
|---|---:|---:|---|
| Baseline | 1 | 1 | Verified |
| Scale Up | 2 | 2 | Verified |
| Scale Down | 1 | 1 | Verified |

The `firebase-bff-567cf55f6` ReplicaSet added a Pod during scale-up and removed it during scale-down. The Service showed one, two, then one Ready endpoint. The final API read-back confirmed that the extra Pod was gone and the original Pod was still Ready. The public BFF health endpoint returned HTTP 200 with `status: ok` at each checkpoint. [Baseline](scaling/baseline.txt) · [Scale up](scaling/scale-up.txt) · [Scale down](scaling/scale-down.txt) · [Health checks](scaling/health-checks.txt) · [Pod logs](scaling/pod-logs.txt)

The Firebase BFF handles API requests and uses Firebase and Cloud Storage for persistent data, so another BFF Pod can serve the same application without copying local data. A Deployment's desired replica count drives the active ReplicaSet, which creates or removes Pods to reach that count. The demo verifies manual replica reconciliation and endpoint health at three checkpoints. Measuring throughput would require a controlled load test. [Reproduction commands](scaling/README.md)

## Previous audit

Offline validation passed in the previous audit. Live GKE inventory, deployment, application smoke test and manual scaling were pending. The audit made no cloud changes.

[Local validation output](offline-validation.txt)

## Source and offline results

| Check | Observed result |
|---|---|
| `m5-gke-deployment` | Audited `50c3b0da8cdb7fdef4379b6205b72a5f37c7ecfc`. A teammate's `local K8s struct` change is included. [GKE offline CI](https://github.com/schen0320/AC215_FurCast/actions/runs/47972769959) and [M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/47972769657) passed at that commit. |
| `milestone4` and `milestone5` | Both pointed to `a706904c09c69a45a2e3e0a6e333e28326e862de`. The branches diverged from the deployment branch. The newer [M4 CI run](https://github.com/schen0320/AC215_FurCast/actions/runs/47985302028) failed in the React/MSW job. Keep the deployment baseline until the team reconciles and validates the changes. |
| Kubernetes manifests | Six Deployments and six internal Services. The demo overlay adds an HTTPS Gateway and an HTTPRoute for the frontend. Kustomize rendering, shell syntax checks, six release tests and the Pulumi mock test passed. |
| Application and infrastructure tests | Backend suite and local TCP integration passed with 76% combined backend/API line coverage. Fifteen CI policy tests, ten monitoring tests and the VM topology mock passed. Tests use local fixtures and mocks where applicable. |
| Model release | Branch contains the example manifest only. The release script now verifies all nine GCS objects against the declared SHA‑256 values before pushing images. Offline tests exercised successful reads, read failures and hash mismatches. The approved model prefix and real object hashes remain pending. |
| Cloud read access | The unauthenticated GKE API request returned HTTP 401. Cloud Console access from the work browser returned HTTP 403. Cluster existence, Pulumi state, quota, APIs, live Firebase configuration and Registry permissions remain unknown. |
| Public address | Public DNS lookups returned no A or AAAA record on December 8. An HTTPS request from the work environment did not reach a verified FurCast endpoint. |

The serving path is frontend → Firebase BFF → inference gateway → Breed, Pawpularity and Austin workers. The BFF uses Firebase Auth, Firestore and the existing GCS bucket. Kubernetes ServiceAccounts are mapped to workload identities for the BFF and the model workers. The `furcast-media` Secret supplies a signing key shared by both BFF replicas during the demo.

## Proposed cloud changes and cost

Use the existing `infrastructure/gke` Pulumi stack `demo` for `furcast-demo` in `us-central1`, project `ac215-508611`. First inventory the live cluster and Pulumi state with an authorized identity. Then review the actual preview, including existing resources, API availability, quota and network ranges. Confirm existing Artifact Registry `furcast215`, bucket `ac215-furcast` and Firebase project `furcast-3ccfe` before any apply.

The stack proposes a dedicated VPC, subnet, Cloud Router and NAT, private Autopilot nodes with an authenticated public control-plane endpoint, workload service accounts and IAM bindings, and a public static IP with a managed TLS certificate. IAM includes Registry read access for the nodes, model-prefix reads for workers, photo-prefix access for the BFF, and project-level Firebase Auth/Firestore access scoped by roles. The publisher needs permission to read the designated model release objects and write to the existing Registry. Public application access adds the HTTPS Gateway and, after the public IP is confirmed, the DNS A record. The demo namespace and media Secret must be bootstrapped separately.

At the six configured requests of 4 vCPU, 10 GiB memory and 10 GiB ephemeral storage in aggregate, the workload estimate is about **$5.49/day**. Cluster management before credits, the forwarding rule and a small NAT bring the standing estimate to about **$8.70/day**. Use **$10–15/day** as a planning allowance for a low-traffic demo before billing and actual usage are checked. A second Firebase BFF Pod adds about **$0.027/hour** at its declared requests. Registry/GCS storage, data transfer, logs and admission adjustments can affect actual charges. [GKE pricing](https://cloud.google.com/kubernetes-engine/pricing) · [Load balancer pricing](https://cloud.google.com/load-balancing/pricing) · [NAT pricing](https://cloud.google.com/nat/pricing)

The earlier audit called for explicit approval for infrastructure changes and IAM, image publication and application deployment, public HTTPS/DNS, test writes and scaling, and any cleanup that changes live resources. The actual Pulumi preview should be attached to the approval request when available.

## Cloud evidence still to collect

| Evidence | What to capture |
|---|---|
| `deployment` | UTC time, commit, six image digests, model release ID, GKE cluster details, six rollout statuses, Pod readiness and Service endpoints. |
| `public-https` | If approved, DNS answer, TLS certificate state, Gateway and HTTPRoute conditions, BFF health through nginx and an unauthenticated API request rejected with 401. |
| `smoke` | Staff sign-in, test intake, photo upload, Breed and Pawpularity outputs, Austin prediction on an eligible record, then refresh and confirm persistence. Capture request IDs or redacted logs and verify service connectivity. |

See the [deployment runbook](../../../M5_DEPLOYMENT.md) for the commands and cleanup sequence. Keep tokens, signed photo URLs, credentials and real shelter records out of the evidence. Capture observed results when each step runs.
