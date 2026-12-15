# Milestone 5 Kubernetes audit

## Manual Kubernetes scaling

On December 15, 2026, the live `firebase-bff` Deployment (cluster `furcast-demo`, namespace `furcast`) was scaled from one replica to two and back to one, twice: first with full command transcripts, then again for terminal screenshots. Both runs used ReplicaSet `firebase-bff-567cf55f6` with the same original Pod `firebase-bff-567cf55f6-d57nq`; only the added Pod differs. The cluster is back at one replica.

In the commands, `k` is shorthand for the target cluster and namespace:

```bash
k=(kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast)
"${k[@]}" scale deployment/firebase-bff --current-replicas=1 --replicas=2
"${k[@]}" rollout status deployment/firebase-bff --timeout=5m
"${k[@]}" scale deployment/firebase-bff --current-replicas=2 --replicas=1
"${k[@]}" rollout status deployment/firebase-bff --timeout=5m
```

### Run 1: command transcripts (19:58–20:00 UTC)

| Stage | Desired / Ready | BFF Pods | Public health | Transcript |
|---|---|---|---|---|
| Baseline | 1 / 1 | `d57nq` | HTTP 200 at 19:58:59 | [baseline.txt](scaling/baseline.txt) |
| Scale up | 2 / 2 | `d57nq`, `khld6` | HTTP 200 at 19:59:45 | [scale-up.txt](scaling/scale-up.txt) |
| Scale down | 1 / 1 | `d57nq` | HTTP 200 at 19:59:52 | [scale-down.txt](scaling/scale-down.txt) |

At 20:00:12 UTC the read-back showed one desired and one Ready replica, and `khld6` returned `NotFound`. The Service's ready endpoints went from one to two to one, and all six Deployments stayed Ready. [Health checks](scaling/health-checks.txt) · [Pod lifecycle logs](scaling/pod-logs.txt)

### Run 2: screenshots (20:04–20:05 UTC)

| Stage | Time (UTC) | Screenshot shows |
|---|---|---|
| [Baseline](scaling/baseline.png) | 20:04:12 | One desired and one Ready replica. The crop ends above the Pod list; the first line is output from an earlier command. |
| [Scale up](scaling/scale-up.png) | 20:05:03 | The scale command, two desired and two Ready replicas, Pods `d57nq` and `sxb4s` Running, health HTTP 200 with `status: ok` |
| [Scale down](scaling/scale-down.png) | 20:05:34 | The scale command, one desired and one Ready replica, `sxb4s` Terminating, health HTTP 200 with `status: ok` |

### What this shows

The BFF keeps no local state: data lives in Firestore and Cloud Storage, and all replicas share the `furcast-media` signing key, so an added Pod serves the same application immediately. Changing the Deployment's replica count makes its ReplicaSet create or remove Pods, and the Service routes requests only to Ready Pods. The public API stayed healthy throughout. These runs verify replica reconciliation and availability, not throughput; that would need a load test. [Reproduction commands](scaling/README.md)

## Other evidence

The [application deployment and read-only smoke test](2026-12-08-gke-app-deployment.md) records six ready services, the programmed Gateway, and the remaining public DNS and TLS checks.

The [infrastructure apply and GCP readback](2026-12-08-gke-infrastructure.md) records the running Autopilot cluster, IAM grants, static IP and certificate status.

The [release verification and shared backend preview](2026-12-08-gke-preview.md) records nine verified model objects, the initialized demo stack, the actual preview and the operator IAM permission gaps.

The [December 8 preflight](2026-12-08-preflight.md) records GKE API enablement, the empty cluster inventory, release blockers, integration CI and the approval plan.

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

See the [README deployment section](../../../../README.md#3-deployment) for the commands and the [clean-up order](../../../../README.md#37-cost-and-clean-up). Keep tokens, signed photo URLs, credentials and real shelter records out of the evidence. Capture observed results when each step runs.
