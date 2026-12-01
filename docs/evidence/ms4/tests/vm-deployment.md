# Shared test VM deployment verification

Verified on 2 December 2026 at 07:38 China Standard Time.

## Automated testing evidence

The deployed application comes from commit `49b2d216b9b00e8ba538427933f908071b3e3f3e`. Its existing [M4 CI run](https://github.com/schen0320/AC215_FurCast/actions/runs/46749642023) completed successfully with all 15 jobs passing. The test implementation and manual reproduction commands are documented in the [testing guide](../../../ms4/testing.md).

| Requirement | Existing implementation and evidence |
| --- | --- |
| Unit tests | Python component tests and React logic tests. |
| Integration tests | FastAPI TestClient, HTTPX, workspace authorization, storage and inference gateway boundary tests. |
| System tests | A seven-container Playwright staff workflow covers sign-in, photo upload, model results, publication and reopened details. The existing [browser screenshot](dashboard-predictions.png) records this deterministic fixture stack. |
| Coverage reports | The existing backend report measures 1,961 statements with 476 uncovered and **76%** line coverage, above the **50%** requirement. See [coverage.txt](coverage.txt). |
| GitHub Actions integration | Push and pull-request events trigger M4 CI. The documented affected-path selection and final CI gate control which checks run. The successful application commit ran all 15 jobs. Reports are uploaded as workflow artifacts. |

These results were reused for the deployment verification.

## Updated services

GCP project `ac215-508611`, VM `furcast-ms4-test`, zone `us-central1-a`, Compose project `furcast-distributed`.

Only `frontend` and `firebase-bff` were rebuilt and recreated. The 160 deployment source files were checked against the candidate Git blob hashes before building. Both recreated containers report the deployment directory `/home/xinran_hu/furcast-ms4-49b2d21-RH2fvm` in their Compose working-directory labels. Its source marker contains the full application commit above.

| Service | Image ID | Started at UTC | Verified state |
| --- | --- | --- | --- |
| frontend | `sha256:debaaedf7c21d2222bf25a7cc547728f4b972fd5e57c5ecfadf31ef5af4ccde6` | 2026-12-01 23:36:14 | Running, healthy |
| firebase-bff | `sha256:4d9dc71644b746af58c5f401f602ff733ed6de0287354f0156e57a963be70f01` | 2026-12-01 23:36:13 | Running |

The deployment exited successfully with status 0.

## Post-deployment checks

- The frontend at VM localhost port 3000 returned HTTP 200.
- The BFF health endpoint through the frontend at `/api/v1/health` returned `status=ok` and `version=firebase-v1`.
- The gateway at `/api/ready` returned `status=ready`.
- Breed, pawpularity, adoption-speed and Austin all reported ready.
- The gateway and four model workers retained their container IDs and remained healthy during the update.
- The frontend retained its loopback binding `127.0.0.1:3000`. A separate Compose override retained the BFF's existing internal-only access.

## Rollback preservation

The previous deployment directories, environment file and credential mount were retained. The old frontend image had already been removed while its container was running, so the container was saved as a rollback image before replacement. The prior BFF image was retained with a rollback tag.

The VM deployment scripts, rollback configuration and build log are retained under `/home/xinran_hu/furcast-ms4-transfer-RH2fvm`.

The checks above verify the service update and health endpoints. The previously committed browser screenshot records the automated fixture workflow.
