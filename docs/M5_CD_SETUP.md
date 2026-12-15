# Enable M5 automatic delivery

CI runs without cloud credentials. Automatic delivery to GKE needs the one-time cloud identity and GitHub Settings below. `schen0320` owns the repository and configures its Settings; a GCP project owner configures the cloud identity.

## How delivery works

A pull request into `main` runs the full **M5 CI** suite; **M5 CI Gate** must pass before merging. Merging pushes to `main`, which starts **M5 GKE application release** ([`m5-deploy.yml`](../.github/workflows/m5-deploy.yml)). Its first job runs `m5-ci.yml` on the pushed commit. The deployment job runs only if that suite passes and `ENABLE_GKE_DEPLOY=true`. It signs in to Google Cloud through Workload Identity Federation, so no service-account key is stored in GitHub.

Other branches do not deploy, with one exception: `adoption_prediction` has its own trust configuration for testing the retraining release path.

## Cloud identity (in place)

Verified on 2026-12-13 in project `ac215-508611`:

| Item | Value |
| --- | --- |
| Workload Identity pool | `furcast-github` |
| Provider used for `main` | `github-main`: accepts only repository `1420585970` (owner `129431284`), `refs/heads/main`, and `.github/workflows/m5-deploy.yml@refs/heads/main` |
| Other providers | `github-adoption` (`adoption_prediction` branch). The former `github-milestone5` provider was deleted after delivery moved to `main`. |
| Deployment service account | `furcast-github-deploy@ac215-508611.iam.gserviceaccount.com`, no keys |
| Its permissions | `iam.workloadIdentityUser` for identities from this repository in the pool; `artifactregistry.writer` on `furcast215`; `container.clusterViewer` on the project; `storage.objectViewer` on `gs://ac215-furcast/distributed/` only; namespace Role `furcast-deployer` ([`bootstrap-rbac.yaml`](../deploy/k8s/bootstrap-rbac.yaml)) |

The namespace Role allows creating and updating application objects and reading Pods, events and the `furcast-media` Secret. It does not allow changing RBAC, deleting resources, creating namespaces or writing Secrets. Because it can change application workloads, only reviewed commits should reach `main`.

To recreate the `main` provider if it is ever deleted:

```bash
gcloud iam workload-identity-pools providers create-oidc github-main \
  --project=ac215-508611 --location=global --workload-identity-pool=furcast-github \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id" \
  --attribute-condition="assertion.repository_owner_id == '129431284' && assertion.repository_id == '1420585970' && assertion.ref == 'refs/heads/main' && assertion.workflow_ref == 'schen0320/AC215_FurCast/.github/workflows/m5-deploy.yml@refs/heads/main'"
```

## GitHub Settings (repository owner)

Environment **gke-demo**: allow deployments from **main** (and `adoption_prediction` while its testing continues), with these environment variables:

| Variable | Value |
| --- | --- |
| `GKE_WIF_PROVIDER` | `projects/62288061054/locations/global/workloadIdentityPools/furcast-github/providers/github-main` |
| `GKE_DEPLOY_SERVICE_ACCOUNT` | `furcast-github-deploy@ac215-508611.iam.gserviceaccount.com` |
| `VITE_FIREBASE_API_KEY` | Public `apiKey` of the Firebase Web app in `furcast-3ccfe` |
| `VITE_FIREBASE_APP_ID` | Public `appId` of the same Web app |

Repository Actions variable: **`ENABLE_GKE_DEPLOY=true`**.

Branch rule on **main**: require status check **M5 CI Gate**. Do not add required reviewers to `gke-demo` if delivery should start without a manual approval.

Use the Firebase Web configuration only; never a service-account JSON key or personal access token.

## Acceptance

1. Merge a reviewed pull request into `main`.
2. The resulting push starts **M5 GKE application release**. Confirm that its CI job passed and its deploy job applied the same commit.
3. Keep the run URL and its `gke-release-<sha>` artifact: image digests, rendered resources, CI run URL, rollout and public health logs.

A skipped deploy job does not show automatic delivery, and neither does a manual deployment.
