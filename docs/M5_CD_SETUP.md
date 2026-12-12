# Enable M5 automatic delivery

CI runs without cloud credentials. CD requires an operator to perform the one-time setup below.
The connected account `beiran129` has push access but no repository administration access.
This is a personal repository: `schen0320` must configure its Settings.

## Current verified state (2026-12-11)

- Project `ac215-508611` exists; GKE `furcast-demo` is RUNNING.
- On 2026-12-11, readback found the existing `furcast-github` pool, `github-main` provider, and `furcast-github-deploy` service account. Inspect them before setup; do not recreate them. A milestone5-specific trust configuration has not been verified.
- The verified model release from `m5-gke-integration-local` is now included as
  `config/gke-model-release.json`; its production code and source branch are unchanged.
- The CI configuration uses `m5-ci.yml`; CD listens for the workflow name **M5 CI**.
- CD deploys from `milestone5` (the branch used for submission), not `main`.
  The repository default branch must contain this `workflow_run` configuration. Making `milestone5` the default is one option; maintaining the matching listener on the existing default branch is another.

## GCP operator: review and provision the deployment identity

The existing pool and deployment service account are reused. An administrator must inspect their permissions and create the milestone5 provider if absent. This is a separate branch trust from the previously approved adoption_prediction provider. This merge does not execute IAM changes.

```bash
gcloud iam workload-identity-pools providers create-oidc github-milestone5 \
  --project=ac215-508611 --location=global --workload-identity-pool=furcast-github \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id" \
  --attribute-condition="assertion.repository_owner_id == '129431284' && assertion.repository_id == '1420585970' && assertion.ref == 'refs/heads/milestone5' && assertion.workflow_ref == 'schen0320/AC215_FurCast/.github/workflows/m5-deploy.yml@refs/heads/milestone5'"
```

Verify the existing service-account federation binding, Artifact Registry writer access, cluster viewer access, read access to approved model objects, and namespace RBAC before enabling delivery. Do not expand roles automatically. This provider accepts only the application release workflow; Austin model deployment uses a separately authorized identity.

## Repository owner: configure GitHub Settings

Ensure the default branch contains the milestone5 M5 CI completion listener. Create environment **gke-demo**, restrict deployment branches to **milestone5**, and add these environment variables:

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
