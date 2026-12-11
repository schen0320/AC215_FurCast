# FurCast GKE infrastructure apply

On December 8, 2026 Eastern time, the approved Pulumi plan completed after CI passed on `f8525167e84c8055135c5056a9f018016a81cc4a`. GCP independently confirmed the `furcast-demo` Autopilot cluster in `us-central1` was `RUNNING` and all 14 reviewed IAM grants were present. The CREATE_CLUSTER operation finished at 2026-12-09 00:39:14 UTC. [GCP readback](2026-12-08-gke-infrastructure-readback.txt)

## CI and controlled apply

- The integration branch ran all 15 M4 CI jobs and the M5 GKE offline workflow successfully at `f852516`. Backend coverage reported 73% across 2,336 statements, and the regression for redacting rejected Firebase tokens passed. [Full M4 CI](https://github.com/schen0320/AC215_FurCast/actions/runs/48194239176) · [M5 GKE offline checks](https://github.com/schen0320/AC215_FurCast/actions/runs/48194238933)
- The plan used the existing `furcast-gke/demo` stack in `gs://ac215-508611-pulumi-state`. It matched the 27 reviewed creations, with zero updates, replacements or deletions. The first apply created 14 entries but failed at five project IAM bindings because the explicit API quota project caused Cloud Resource Manager to return `403 SERVICE_DISABLED`. [Initial apply transcript](2026-12-08-gke-infrastructure-first-apply.txt)
- IAM policy reads succeeded with the same account and the default API quota routing. The retry used that routing and a saved plan containing only the 13 remaining approved creations, with 14 unchanged. The second apply completed in 4 minutes 44 seconds. API enablement was outside the retry. [Successful retry transcript](2026-12-08-gke-infrastructure-resumed-apply.txt)

## Verified results

| Check | Observed result |
|---|---|
| GKE | `ac215-508611/us-central1/furcast-demo` was `RUNNING`, Autopilot, GKE `1.36.4-gke.2377003`. GCP returned private nodes, a public control plane, Dataplane V2, standard Gateway API and the pool `ac215-508611.svc.id.goog`. |
| VPC and NAT | Node subnet `10.86.0.0/20`, Pods `10.88.0.0/16`, Services `10.87.0.0/20`. Public Cloud NAT uses automatic addresses. |
| Public address and certificate | `furcast-demo-ip` reserved `8.232.136.9`. Managed certificate `furcast-demo-tls` for `furcast.dpdns.org` was `PROVISIONING`. |
| IAM | All 14 grants confirmed across the GKE project, Firebase project, existing Artifact Registry, GCS bucket and the four Workload Identity service accounts. |

Image publication, Kubernetes application deployment, DNS and HTTPS activation, live application tests, manual scaling and cleanup are separate pending approvals. The infrastructure readback does not establish application or model readiness.
