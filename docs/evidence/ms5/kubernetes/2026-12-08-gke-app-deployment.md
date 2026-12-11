# FurCast GKE application deployment

The approved deployment completed on December 8, 2026 Eastern time. Commit `f8525167e84c8055135c5056a9f018016a81cc4a` was built for `linux/amd64`, published to `furcast215` and deployed to namespace `furcast` on `ac215-508611/us-central1/furcast-demo`. All six Deployments were `1/1 Ready` and pinned to their verified digests. [Release manifest](2026-12-08-gke-app-release.json) · [Build and deploy transcript](2026-12-08-gke-app-publish-and-deploy.txt)

## Verified state

| Check | Actual result |
|---|---|
| Release inputs | Nine objects under `distributed/2026-12-08-v1` passed the SHA-256 gate before build. Six image indexes and their Linux AMD64 manifests were read back from Artifact Registry. |
| Kubernetes | The namespace and media Secret were created after server-side dry runs. The deployment script passed its server-side dry run and applied the pinned release. Each service had one ready Pod and one ready endpoint. |
| External load balancer | Gateway `furcast` was `Accepted=True` and `Programmed=True` at `8.232.136.9`. HTTPRoute was `Accepted=True` and `ResolvedRefs=True`. The Google Cloud forwarding rule listens on TCP 443, targets the intended managed certificate, and reported a healthy frontend backend. |
| GKE read-only smoke | Through temporary Kubernetes port-forwards, `/healthz` and `/api/v1/health` returned HTTP 200, and unauthenticated `/api/v1/animals` returned HTTP 401. The inference gateway returned HTTP 200 for `/api/ready` with all three model workers ready. |
| Browser | Headless Chromium opened the live GKE frontend through a temporary local port-forward and navigated from its landing page to sign-in. [Signed-out screen](2026-12-08-gke-app-signin.png) |
| Public DNS and TLS | The A query for `furcast.dpdns.org` returned zero answers. Certificate `furcast-demo-tls` was `PROVISIONING` and the domain status was `FAILED_NOT_VISIBLE`. |

The first publish attempt ended before any build because the local Firebase API DNS lookup failed. The endpoint resolved on retry, and the same tested commit published successfully. During Gateway reconciliation, one readback briefly omitted the `Programmed` condition. The final Kubernetes readback and Compute forwarding-rule check confirmed the programmed Gateway.

[Cluster, certificate and smoke readback](2026-12-08-gke-app-readback.txt)

Public browser access requires the DNS-only A record `furcast.dpdns.org → 8.232.136.9` and certificate activation. Real Firebase login, intake/photo writes, model output acceptance and manual BFF scaling remain pending.
