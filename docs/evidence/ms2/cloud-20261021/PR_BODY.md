The MS2 Docker images failed behind the managed cloud proxy with `UnknownIssuer`. Add optional ephemeral BuildKit CA mounts and a Compose override so the four MS2 images build with TLS verification enabled. Preserve dependency locks and all DVC pointers.

Record actual cloud verification commands, errors, test outputs and attempted app screenshot capture under `docs/evidence/ms2/cloud-20261021/`. Real-data execution remains blocked by absent payloads, invalid/empty ADC and denied GCS egress. No GCS roundtrip, new real-data metrics or real image inference is claimed.

Validation: all three required images and optional Adoption image built; native preprocessing 8 and Adoption 17 synthetic tests passed; container preprocessing 8 and photo guards 4 passed. Base/cloud Compose configurations passed. Container Adoption 17 tests passed; container API served HTML 200 with expected model-missing 503 responses. Chromium screenshot attempts timed out.

Target: milestone2. Draft for team review; do not merge or finalize the milestone until teammates confirm. Secure authentication and continuation steps are in the evidence README.
