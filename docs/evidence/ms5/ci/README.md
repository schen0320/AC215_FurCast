# M5 CI/CD submission evidence

Updated 2026-12-14. Scope: assignment objective 2.

| Requirement | Implementation and evidence |
| --- | --- |
| Container unit tests | Frontend build stage, BFF/collector production images, four serving images and model component suites; all 15 CI jobs passed on main 63f12e6 |
| API integration on every PR | Full-suite PR selection, real HTTP/TCP and six-container fixture workflow; M5 CI Gate rejects failures and unexpected skips |
| Main merge automatically deploys Kubernetes | main push calls reusable M5 CI and exact-SHA image build/rollout; successful main [run 49156589405](https://github.com/schen0320/AC215_FurCast/actions/runs/49156589405), commit 9e38bd6 |
| API/backend coverage >=70%, document gaps | **2116/2941 = 71.95%** on main 63f12e6; [module/function gap inventory](test-gaps-63f12e6.md) |

## Successful delivery and recovery

The successful main run 49156589405 contains six ready deployments, image digests, rendered resources, CI provenance, rollout and public health logs in its gke-release artifact.

The latest audited [main run 49193779199](https://github.com/schen0320/AC215_FurCast/actions/runs/49193779199) passed all 15 CI jobs, then received HTTP 503 immediately after rollout. It restored the previous deployment snapshot and verified public health. The overall run correctly failed. Keep its diagnostics as recovery evidence; do not label it successful.

The submission fix waits for public routing to converge, with bounded retries. Persistent HTTP, application-status, invalid-JSON and connection errors still fail. Its PR and final main release must pass before accepting that final revision.

## Reports and limitations

Download backend-reports, application-reports, react-reports, image reports, component reports and gke-release-<sha> from the final successful release. Backend reports include coverage.json/xml/HTML, logs and test-gaps.md. Test artifacts expire after 14 days; release artifacts after 30 days.

Fixture tests do not prove real Firebase sign-in, cloud writes or released model behavior. Historical PetFinder containers are outside the active application. See [component inventory and coverage scope](../../../M5_CICD.md).

Model metrics, mature-cohort restrictions and non-deployable historical replay are documented in [M5_ML_METRICS.md](../../../M5_ML_METRICS.md); those rules are unchanged.

## Historical baseline

[Run 48202680970](https://github.com/schen0320/AC215_FurCast/actions/runs/48202680970) measured 71.56% on older source. [Its gap inventory](test-gaps-ae8673b.md) is retained for provenance, not the current percentage.
