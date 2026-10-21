# Cloud MS2 verification — 2026-10-21

Inspected target: `milestone2` at `28629c25384b0d6d1a673d8615269f1650e282e0`.
Working branch: `codex/ms2-cloud-verification`. Initial tracked/untracked status was clean.
The original `work` branch and teammates' source, DVC pointers, remotes and lockfiles
were preserved. No bucket IAM change, pointer regeneration, merge, milestone
finalization or Canvas submission was performed.

Each `*.json` records the exact command, timestamp and underlying exit status;
its matching `*.log` contains captured output. A recorder exit of zero is not a
child-command pass. `gcs-roundtrip.json` is the publishing script's own failed
result, not a successful storage verification. Scripts used for the independent
consumer and recording commands are retained here; their absolute paths describe
this instance.

## Results from this instance

- Docker daemon 28.4.0; Compose v2.40.3. Base and cloud Compose configuration passed.
- Required preprocessing, photo-training and API images built; optional Adoption
  image built. See `docker-cloud-build` and `docker-adoption-build`.
- Initial build failed because uv could not verify the proxy issuer. The four
  Dockerfiles now accept an optional BuildKit CA secret; `compose.cloud.yaml`
  supplies a combined trusted bundle. The mount is ephemeral, TLS stays enabled,
  and normal builds do not require the cloud override. Lockfiles are unchanged.
- Native synthetic checks: preprocessing 8 passed; Adoption 17 passed after
  correcting the invocation's PYTHONPATH. Initial wrong-path failure is retained.
- Container preprocessing 8 passed; photo guard tests 4 passed; Adoption 17 passed. These synthetic
  checks do not establish dataset availability or model accuracy.
- Container frontend served HTTP 200 after startup readiness polling; browser
  requests reached `/api/metrics`, which correctly returned 503. Initial immediate
  HTTP check raced startup and was corrected.
- Native frontend served HTTP 200 and declares calls to `/api/assess` and
  `/api/metrics`; health correctly returned 503 without a model. This is a
  missing-model behavior check, not real image inference.
- `bash scripts/run_ms2.sh` exited 2: `Missing raw/pawpularity.zip. Restore the DVC inputs first.`
  Screenshot capture was attempted twice with Chromium and timed out (exit 124);
  no screenshot artifact was produced. Browser HTTP requests are in API logs.
  No real preprocessing, baseline fitting, real inference, or new real-data
  metrics were produced. Historical metrics were not reused as current evidence.
- `scripts/publish_data.py` was inspected: it hashes six owner-scoped payloads,
  pushes their existing pointers, restores into an independent temporary cache,
  and compares SHA256. Its invocation exited 1 on missing `raw/pawpularity.zip`
  before uploading. The other referenced payload directories are absent too.
- ADC SDK check failed: the injected `gcp/empty/application_default_credentials.json`
  has no valid credential type. Environment manifest has no connections; platform
  reports no outbound identity. Google Cloud CLI is not installed. An existing
  GOOGLE_APPLICATION_CREDENTIALS variable alone did not establish authentication.
- GCS request failed with proxy HTTP 403. Independent DVC consumer created from
  pointer/config copies started with no object cache. After fixing the local
  DVC site-cache path, its real pull encountered the same invalid ADC and proxy
  403 repeatedly; the agent interrupted it (DVC exit 252), rather than claim a
  completed download. No object restoration or SHA256 comparison succeeded.
- GitHub repository API request failed `Forbidden`; Git fetch works separately.
  Do not infer API or push permission from successful Git read access.

## Secure prerequisites and continuation

1. In cloud environment settings, connect a supported GCP outbound identity with
   access to `gs://ac215-furcast`, then confirm its ready state and matching
   manifest alias. Do not use the empty placeholder or overwrite platform-managed
   credential files. Account `songhao0320@gmail.com` having bucket permission does
   not authenticate this executor. Never paste credentials or verification codes
   into chat or commit them.
2. If this product does not offer a suitable GCP connection, use an authorized
   machine with Google Cloud CLI and `gcloud auth application-default login`
   through Google's own secure flow, or provision supported workload identity / ADC
   through the environment's secure credential mechanism. CLI login alone is not
   ADC login. Do not embed credentials in scripts or use proxy secret placeholders
   as local JSON keys.
3. A configuration draft adds `storage.googleapis.com`, `oauth2.googleapis.com`,
   `sts.googleapis.com`, `iamcredentials.googleapis.com`, `accounts.google.com`,
   and `api.github.com`. Review/save/apply in environment settings and publish the
   environment as required by the product. Saving the draft did not apply policy.
4. After authentication/network access works, pull the existing pointers into an
   empty consumer first. Missing objects require the owner to publish actual
   payloads from the machine holding them; do not overwrite pointers. Run
   `scripts/publish_data.py` there and retain its successful SHA256 report.
5. In this checkout restore raw/reference inputs and any required model artifacts.
   Then run the real pipeline with the tested cloud build configuration below.
   Verify preparation/training exit status, newly generated metrics, model
   readiness, a real image prediction and visible frontend result. Capture a new
   screenshot with a model prediction; the missing-model screenshot is not that.

```bash
cd /workspace/AC215_FurCast
export DVC_SITE_CACHE_DIR=/workspace/.cache/dvc
export UV_CACHE_DIR=/workspace/.cache/uv
export BUILDX_CONFIG=/workspace/.cache/buildx
export FURCAST_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
# Use the existing isolated checkout; do not create a worktree unless requested.
# After the required data is restored:
bash scripts/run_ms2.sh -f compose.yaml -f compose.cloud.yaml
```

Use the environment's combined trusted CA bundle, never disable certificate
verification. The cloud override covers the four built MS2 images; optional Breed
has not been built or run here. The owner-scoped publish script does not publish
Austin/Breed artifacts. Bucket object availability remains unknown, not disproven,
because authentication and policy checks failed first.

## Review

Draft PR: https://github.com/schen0320/AC215_FurCast/pull/8 targeting `milestone2`.
Git push and GraphQL PR creation succeeded after committing and pushing the branch.
The earlier REST API Forbidden result did not establish that GraphQL was unavailable.
No merge or milestone submission was performed.
