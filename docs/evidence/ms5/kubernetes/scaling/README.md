# Firebase BFF manual scaling

The target is Deployment `firebase-bff` in namespace `furcast` on GKE cluster `furcast-demo` (`ac215-508611`, `us-central1`). The BFF serves the public API through the frontend and stores application data in Firebase and Cloud Storage, so an additional Pod can serve requests without copying local state.

## Observed results

Run date: December 15, 2026 UTC. The checkout and the Artifact Registry tag for the live BFF image both pointed to `6d4b43b3a3886c452f028c6bb54190c8ef34c56d`. The Deployment stayed on revision 13 and ReplicaSet `firebase-bff-567cf55f6` for the run.

| Health check (UTC) | Stage | Ready Pods | Public health |
|---|---|---|---|
| 19:58:59 | [Baseline](baseline.txt) | `firebase-bff-567cf55f6-d57nq` | HTTP 200 |
| 19:59:45 | [Scale up](scale-up.txt) | `firebase-bff-567cf55f6-d57nq`, `firebase-bff-567cf55f6-khld6` | HTTP 200 |
| 19:59:52 | [Scale down](scale-down.txt) | `firebase-bff-567cf55f6-d57nq` | HTTP 200 |

At 20:00:12 UTC, Kubernetes reported one desired and one Ready replica. Querying `firebase-bff-567cf55f6-khld6` returned `NotFound`. A second run at 20:04–20:05 UTC was captured as [terminal screenshots](../README.md#run-2-screenshots-2004-2005-utc). [HTTP responses](health-checks.txt) · [Timestamped BFF lifecycle logs](pod-logs.txt)

## Reproduce the demonstration

Use the existing cluster and an account authorized to update the target Deployment's `scale` subresource. Confirm no HPA or active release is reconciling the replica count. Capture UTC timestamps and `git rev-parse HEAD` in each transcript. Save the live Deployment revision and image digest alongside the checkout SHA.

```bash
gcloud container clusters get-credentials furcast-demo --region us-central1 --project ac215-508611
k=(kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast)
"${k[@]}" get namespace furcast
"${k[@]}" get hpa
"${k[@]}" auth can-i patch deployment/firebase-bff --subresource=scale
```

Run these checks before scaling and after each rollout. Record the BFF Pod names and their Ready status. The Service's EndpointSlice should list the same ready BFF Pods.

```bash
date -u +%Y-%m-%dT%H:%M:%SZ
git rev-parse HEAD
"${k[@]}" get deployments,pods -o wide
"${k[@]}" get deployment/firebase-bff -o 'custom-columns=NAME:.metadata.name,DESIRED:.spec.replicas,READY:.status.readyReplicas'
"${k[@]}" get endpointslices -l kubernetes.io/service-name=firebase-bff \
  -o 'custom-columns=SLICE:.metadata.name,PODS:.endpoints[*].targetRef.name,READY:.endpoints[*].conditions.ready'
curl --silent --show-error --fail --max-time 20 --write-out '\nHTTP %{http_code}\n' \
  https://furcast.dpdns.org/api/v1/health
```

Starting from one Ready replica, run the scale-up and verify two Ready replicas before scaling down. Set `removed_pod` to the name of the Pod removed during scale-down. Confirm the final Deployment and EndpointSlice are back to one Ready Pod. If scale-up verification fails and the same Deployment revision still desires two replicas, use the guarded scale-down command to restore one.

```bash
"${k[@]}" scale deployment/firebase-bff --current-replicas=1 --replicas=2
"${k[@]}" rollout status deployment/firebase-bff --timeout=5m
# Capture the two-replica checks here.
"${k[@]}" scale deployment/firebase-bff --current-replicas=2 --replicas=1
"${k[@]}" rollout status deployment/firebase-bff --timeout=5m
"${k[@]}" wait --for=delete "pod/$removed_pod" --timeout=4m
# Capture the restored one-replica checks here.
```

Use `kubectl logs pod/<pod-name> -c firebase-bff --timestamps` for each BFF Pod and retain only relevant lifecycle lines. The public health check is unauthenticated and returns process health. Measuring request capacity or latency requires a separate load test.
