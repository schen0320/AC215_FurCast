#!/usr/bin/env bash
# Run once by an existing GCP administrator; does not grant any project roles.
set -euo pipefail
gcloud iam workload-identity-pools providers create-oidc github-adoption \
  --workload-identity-pool=furcast-github --location=global --project=ac215-508611 \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping=google.subject=assertion.sub,attribute.repository_id=assertion.repository_id \
  --attribute-condition="assertion.repository_owner_id == '129431284' && assertion.repository_id == '1420585970' && assertion.ref == 'refs/heads/adoption_prediction' && assertion.workflow_ref == 'schen0320/AC215_FurCast/.github/workflows/m5-deploy.yml@refs/heads/adoption_prediction'"
