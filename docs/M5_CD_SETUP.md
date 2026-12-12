# Enable M5 automatic delivery

CI runs without cloud credentials. CD requires an operator to perform the one-time setup below.
The connected account `beiran129` has push access but no repository administration access.
This is a personal repository: `schen0320` must configure its Settings.

## Current verified state (2026-12-11)

- Project `ac215-508611` exists; GKE `furcast-demo` is RUNNING.
- There is no user-managed Workload Identity Federation pool or dedicated GitHub deploy service account.
- The verified model release from `m5-gke-integration-local` is now included as
  `config/gke-model-release.json`; its production code and source branch are unchanged.
- The CI configuration uses `m5-ci.yml`; CD listens for the workflow name **M5 CI**.
- CD deploys from `milestone5` (the branch used for submission), not `main`.
  The repository default branch must be `milestone5`, because `workflow_run` only uses the default branch's workflow file.

## GCP operator: review and provision the deployment identity

These commands change IAM. Review the exact permissions before running them.
They create no cluster, service-account key, or model objects. Existing identities are not reused.

```bash
set -euo pipefail
project=ac215-508611
number=62288061054
sa=furcast-github-deploy@$project.iam.gserviceaccount.com
pool=furcast-github
provider=github-milestone5

gcloud iam service-accounts create furcast-github-deploy --project="$project" \
  --display-name="FurCast main GitHub Actions deployment"

gcloud iam workload-identity-pools create "$pool" --project="$project" \
  --location=global --display-name="FurCast GitHub Actions"

gcloud iam workload-identity-pools providers create-oidc "$provider" \
  --project="$project" --location=global --workload-identity-pool="$pool" \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id" \
  --attribute-condition="assertion.repository_owner_id == '129431284' && assertion.repository_id == '1420585970' && assertion.ref == 'refs/heads/milestone5' && assertion.workflow_ref == 'schen0320/AC215_FurCast/.github/workflows/m5-deploy.yml@refs/heads/milestone5'"

gcloud iam service-accounts add-iam-policy-binding "$sa" --project="$project" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/attribute.repository_id/1420585970"

gcloud artifacts repositories add-iam-policy-binding furcast215 \
  --project="$project" --location=us-central1 \
  --member="serviceAccount:$sa" --role=roles/artifactregistry.writer

gcloud projects add-iam-policy-binding "$project" \
  --member="serviceAccount:$sa" --role=roles/container.clusterViewer

gcloud storage buckets add-iam-policy-binding gs://ac215-furcast \
  --member="serviceAccount:$sa" --role=roles/storage.objectViewer \
  --condition="expression=resource.name.startsWith('projects/_/buckets/ac215-furcast/objects/distributed/2026-12-08-v1/'),title=furcast-reviewed-model-release"

gcloud container clusters get-credentials furcast-demo --region=us-central1 --project="$project"
sed "s/REPLACE_WITH_APPROVED_DEPLOY_SERVICE_ACCOUNT_EMAIL/$sa/" \
  deploy/k8s/bootstrap-rbac.yaml > /tmp/furcast-github-rbac.yaml
kubectl --context=gke_ac215-508611_us-central1_furcast-demo \
  apply --dry-run=server -f /tmp/furcast-github-rbac.yaml
kubectl --context=gke_ac215-508611_us-central1_furcast-demo \
  apply -f /tmp/furcast-github-rbac.yaml
```

If a resource already exists, inspect its configuration before reusing it.
The namespace Role allows application updates and readback; it does not allow
changing RBAC, deleting resources, creating namespaces, or writing Secrets.
Deployment access still permits changing application workloads, so only reviewed milestone5 commits should merge.

## Repository owner: configure GitHub Settings

Set the repository default branch to **milestone5**. Create environment **gke-demo**, restrict deployment branches to **milestone5**, and add these environment variables:

| Variable | Value |
| --- | --- |
| GKE_WIF_PROVIDER | projects/62288061054/locations/global/workloadIdentityPools/furcast-github/providers/github-milestone5 |
| GKE_DEPLOY_SERVICE_ACCOUNT | furcast-github-deploy@ac215-508611.iam.gserviceaccount.com |
| VITE_FIREBASE_API_KEY | Existing Firebase Web app's public apiKey |
| VITE_FIREBASE_APP_ID | Existing Firebase Web app's public appId |

Set repository Actions variable **ENABLE_GKE_DEPLOY=true** only after setup and
public DNS/TLS are ready. Use the Firebase Web configuration, never a service-account
JSON key or personal access token. The Google login on a developer's PC is not used by Actions.

Protect milestone5 with required check **M5 CI Gate** (the job name).
Keep the existing **M5 GKE offline checks** requirement if configured.
For delivery without a manual approval step, do not add required environment reviewers.

## Final cloud acceptance

1. Review PR #17 and integrate the tested M5 application into milestone5 through a PR.
2. The milestone5 push must pass the full M5 CI, then automatically start
   **M5 GKE application release** for the same commit.
3. Retain the successful release URL and its `gke-release-<sha>` artifact:
   image digests, rendered resources, CI provenance, rollout and public health logs.
4. A skipped deployment does not satisfy this requirement. A manual deployment
   does not prove automatic delivery after milestone5 merges.

No IAM, repository Settings or live application was changed while preparing this guide.
