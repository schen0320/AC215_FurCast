# FurCast GKE release and shared stack preview

The subsequent [infrastructure apply](2026-12-08-gke-infrastructure.md) completed the approved plan after the integration CI passed.

On December 8, 2026, all nine model files at `gs://ac215-furcast/distributed/2026-12-08-v1/` matched their approved SHA-256 digests. Pulumi then initialized the approved empty `furcast-gke/demo` stack and completed a preview against the shared GCS backend. After the reported IAM grants, the active operator passed the checks for all three previously missing permissions. A refreshed shared-backend preview still showed 27 creates and zero updates, replacements or deletes. [Post-grant readback](2026-12-08-iam-grant-verification.txt)

## Release verification

- Source commit `56daa32d708bfaaae33528dac9d00f66d3a24546`, manifest blob `989dc0acda00beab7299e7a811eb375f7b4e80aa`. The pinned manifest is the only change from the previous integration tip. All 15 selected M4 CI jobs and the GKE offline workflow passed. [Manifest](https://github.com/schen0320/AC215_FurCast/blob/56daa32d708bfaaae33528dac9d00f66d3a24546/config/gke-model-release.json) · [M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/48108059324) · [GKE checks](https://github.com/schen0320/AC215_FurCast/actions/runs/48108059554)
- `python3 scripts/gke/verify_model_release.py config/gke-model-release.json` streamed and verified the real objects through the active Google Cloud account. Breed had one object, Pawpularity three and Austin five, totaling 107,579,633 bytes (102.60 MiB). [Object verification transcript](2026-12-08-model-verification.txt)
- Image publication, model startup and inference acceptance remain pending. The local Docker daemon was unavailable during preparation and the GKE auth plugin was absent from PATH.
- Integrating `milestone5` at `514eb52` adds the Firebase login clock-skew fix and CI improvements. The local candidate logs only the verification error class, since SDK messages can contain a malformed token. The backend suite and credential redaction regression passed with 73% line coverage across the expanded 2,336-statement CI scope. The release manifest and Pulumi inputs match the reviewed versions.

## Shared backend

Backend `gs://ac215-508611-pulumi-state` initially listed no objects or stacks. The operator's bucket permission check returned the requested metadata and object permissions. The first local disposable preview produced a region-list warning with Application Default Credentials. Using the active gcloud identity resolved the warning.

After the user approved initialization and preview, Pulumi v3.278.0 logged in to the shared backend and initialized `furcast-gke/demo` with the passphrase provider. The passphrase is stored in the operator's local macOS Keychain. Pulumi reported zero resources in the stack. The persisted backend contains its metadata, the empty stack checkpoint and its backup. The post-preview GKE inventory returned an empty array. [Shared backend preview](2026-12-08-shared-pulumi-preview.txt) · [GCS and GKE readback](2026-12-08-post-preview-state.txt)

## Preview for approval

The reviewed preview showed **27 creates, zero updates, zero replacements and zero deletes**. It includes one Pulumi stack record and 26 GCP resource or IAM membership entries.

| Scope | Planned changes |
|---|---|
| Network | Dedicated VPC, subnet, Cloud Router and Cloud NAT in `us-central1`. Node, Pod and Service CIDRs are `10.86.0.0/20`, `10.88.0.0/16` and `10.87.0.0/20`. |
| GKE | Autopilot cluster `furcast-demo` with private nodes, public control-plane endpoint, REGULAR channel, standard Gateway API, deletion protection and Workload Identity pool `ac215-508611.svc.id.goog`. |
| IAM | Five service accounts and 14 IAM memberships. Node roles cover GKE runtime and Registry read. Workload Identity binds the BFF and three workers to their service accounts. Three conditional bucket grants cover the model paths. The BFF receives Firestore/Auth and quota roles in `furcast-3ccfe`, a quota role in `ac215-508611`, and photo access under `furcast/`. |
| Public entry | Reserve one global static IPv4 address and one managed TLS certificate for `furcast.dpdns.org`. Gateway, HTTPRoute and the DNS-only A record are later deployment steps. |

Existing Registry `furcast215`, model and photo bucket `ac215-furcast`, Firebase project, and Pulumi state bucket are reused. The currently staged model release needs no uploads. Any subsequent image publish would build six `linux/amd64` images at the reviewed commit after rechecking the model bytes.

| Initially missing permission | Scope and purpose |
|---|---|
| `resourcemanager.projects.setIamPolicy` | `ac215-508611`, to add the node runtime and BFF quota memberships. |
| `artifactregistry.repositories.setIamPolicy` | `furcast215` in `us-central1`, to add node Registry reader. |
| `iam.serviceAccounts.setIamPolicy` | Missing from the project's effective permissions for the current operator. Needed to add Workload Identity bindings on the four new service accounts. |

The initial checks confirmed the GKE and Compute create permissions, service account creation, Firebase project IAM read/write, shared bucket IAM read/write and Registry artifact upload. The post-grant check confirmed the additional project, service account and Registry IAM write permissions. [Initial effective IAM checks](2026-12-08-iac-iam-preflight.txt)

The six declared Pods, management fee, one global forwarding rule and small NAT estimate total **$0.361–0.364/hour**, before credits, admission adjustments and usage charges. Four hours at the low-traffic planning rate is **$1.67–2.50**. The second BFF replica adds about **$0.0273/hour**. The estimate assumes teardown after the demonstration. Shared resource usage and cleanup are outside this estimate. [GKE prices](https://cloud.google.com/kubernetes-engine/pricing) · [Load balancing prices](https://cloud.google.com/load-balancing/pricing) · [NAT prices](https://cloud.google.com/vpc/network-pricing)

Apply and the previewed IAM grants require separate approval. Image publication, Kubernetes deployment, public HTTPS/DNS, real acceptance writes, BFF scaling and cleanup also retain their individual approval scopes. No live application endpoint or scaling evidence exists yet.
